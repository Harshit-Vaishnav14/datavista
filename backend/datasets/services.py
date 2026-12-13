"""Reading, typing, quality-checking and cleaning uploaded tables.

Everything is kept as text until it is typed, so no information is lost on
upload and the cleaning steps can show exactly what they would change.
"""
import io
import json
import os
import re
import warnings

import numpy as np
import pandas as pd
from django.conf import settings
from django.core.cache import cache

ALLOWED_EXTENSIONS = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json"}
CURRENCY_RE = re.compile(r"(?i)(rs\.?|inr|usd|[₹$€£,\s])")
NUMBERLIKE_RE = re.compile(r"^[-+]?[\d,]*\.?\d+$")

ROLES = ["date", "revenue", "cost", "quantity", "order_id", "customer", "product", "category", "region"]
ROLE_LABELS = {
    "date": "Date",
    "revenue": "Revenue / Sales amount",
    "cost": "Cost / Expense",
    "quantity": "Quantity",
    "order_id": "Order / Invoice ID",
    "customer": "Customer",
    "product": "Product",
    "category": "Category",
    "region": "Region",
}
ROLE_TYPES = {"date": "date", "revenue": "number", "cost": "number", "quantity": "number"}


class DatasetError(ValueError):
    """A problem with the uploaded file that the user can fix."""


# ---------- reading ----------
def _cell_to_text(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    if isinstance(v, pd.Timestamp) or hasattr(v, "isoformat"):
        try:
            return v.date().isoformat() if getattr(v, "hour", 0) == 0 and getattr(v, "minute", 0) == 0 else v.isoformat(sep=" ")
        except Exception:
            return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else format(v, ".15g")
    return str(v)


def _tidy_headers(columns):
    seen, out = {}, []
    for i, c in enumerate(columns):
        name = re.sub(r"\s+", " ", str(c)).strip() or f"Column {i + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        out.append(name)
    return out


def read_table(fileobj, filename, size=None):
    """Parse an upload into a DataFrame of text cells. Raises DatasetError for anything the user can fix."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DatasetError("Unsupported file type. Upload CSV, TSV, XLSX, XLS or JSON.")
    if size is not None and size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise DatasetError(f"File is larger than {settings.MAX_UPLOAD_MB} MB.")
    try:
        fileobj.seek(0)
        if ext in {".csv", ".tsv", ".txt"}:
            raw = fileobj.read()
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("latin-1")
            if not text.strip():
                raise DatasetError("The file is empty.")
            df = pd.read_csv(io.StringIO(text), sep=None, engine="python", dtype=str, keep_default_na=False)
        elif ext in {".xlsx", ".xls"}:
            df = pd.read_excel(fileobj, engine="openpyxl" if ext == ".xlsx" else "xlrd", dtype=object)
        else:
            data = json.loads(fileobj.read().decode("utf-8-sig"))
            if isinstance(data, dict):
                lists = [v for v in data.values() if isinstance(v, list)]
                data = lists[0] if lists else [data]
            if not isinstance(data, list) or not data:
                raise DatasetError("JSON must contain a list of records.")
            df = pd.json_normalize(data)
    except DatasetError:
        raise
    except Exception as exc:  # parser errors vary a lot between formats
        raise DatasetError(f"Could not read this file ({exc.__class__.__name__}). Check that it is a valid {ext[1:].upper()} file.")

    df.columns = _tidy_headers(df.columns)
    df = df.apply(lambda col: col.map(_cell_to_text)).astype(object)
    df = df[~(df.apply(lambda col: col.str.strip()) == "").all(axis=1)].reset_index(drop=True)
    if df.empty:
        raise DatasetError("The file has column names but no data rows.")
    if len(df.columns) > settings.MAX_DATASET_COLUMNS:
        raise DatasetError(f"Too many columns (limit {settings.MAX_DATASET_COLUMNS}).")
    if len(df) > settings.MAX_DATASET_ROWS:
        raise DatasetError(f"Too many rows (limit {settings.MAX_DATASET_ROWS:,}).")
    return df


def to_csv_bytes(df):
    return df.to_csv(index=False).encode("utf-8")


def read_normalized(fileobj):
    fileobj.seek(0)
    return pd.read_csv(fileobj, dtype=str, keep_default_na=False).astype(object)


# ---------- typing ----------
def to_number(series):
    s = series.astype(str).str.strip().str.replace(CURRENCY_RE, "", regex=True)
    s = s.str.replace(r"^\((.*)\)$", r"-\1", regex=True)
    return pd.to_numeric(s.where(s != ""), errors="coerce")


def to_date(series):
    s = series.astype(str).str.strip()
    candidate = (s != "") & ~s.str.match(NUMBERLIKE_RE) & s.str.contains(r"\d")
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    # Year-first strings (2026-06-11) are unambiguous. Only other layouts (11/06/2026) are read day-first, as in India.
    iso = candidate & s.str.match(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}")
    for mask, dayfirst in ((iso, False), (candidate & ~iso, True)):
        if mask.any():
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parsed = pd.to_datetime(s[mask], errors="coerce", dayfirst=dayfirst, format="mixed")
            out.loc[mask] = parsed.dt.tz_localize(None) if getattr(parsed.dt, "tz", None) is not None else parsed
    return out


def detect_dtypes(df):
    dtypes = {}
    for col in df.columns:
        s = df[col].astype(str).str.strip()
        filled = s[s != ""]
        if filled.empty:
            dtypes[col] = "text"
            continue
        sample = filled.sample(min(len(filled), 2000), random_state=1) if len(filled) > 2000 else filled
        date_ratio = to_date(sample).notna().sum() / len(sample)
        num_ratio = to_number(sample).notna().sum() / len(sample)
        dtypes[col] = "date" if date_ratio >= 0.8 else "number" if num_ratio >= 0.8 else "text"
    return dtypes


def typed_frame(df, dtypes):
    out = pd.DataFrame(index=df.index)
    for col in df.columns:
        kind = dtypes.get(col, "text")
        if kind == "date":
            out[col] = to_date(df[col])
        elif kind == "number":
            out[col] = to_number(df[col])
        else:
            s = df[col].astype(str).str.strip()
            out[col] = s.where(s != "")
    return out


# ---------- quality ----------
def quality_report(df, dtypes):
    norm = df.apply(lambda c: c.astype(str).str.strip())
    total_rows, total_cols = len(df), len(df.columns)
    duplicates = int(norm.duplicated().sum())
    missing_mask = norm == ""
    missing = int(missing_mask.to_numpy().sum())
    columns, invalid_total = [], 0
    for col in df.columns:
        blank = missing_mask[col]
        invalid = 0
        if dtypes[col] == "number":
            invalid = int(((~blank) & to_number(norm[col]).isna()).sum())
        elif dtypes[col] == "date":
            invalid = int(((~blank) & to_date(norm[col]).isna()).sum())
        invalid_total += invalid
        columns.append({"name": col, "dtype": dtypes[col], "missing": int(blank.sum()), "invalid": invalid, "unique": int(norm[col][~blank].nunique())})
    cells = max(total_rows * total_cols, 1)
    penalty = 0.4 * (duplicates / max(total_rows, 1)) + 0.4 * (missing / cells) + 0.2 * (invalid_total / cells)
    score = round(max(0.0, 1 - penalty) * 100, 1)
    return {
        "total_rows": total_rows,
        "total_cols": total_cols,
        "duplicate_rows": duplicates,
        "missing_values": missing,
        "invalid_records": invalid_total,
        "score": score,
        "details": {"columns": columns, "formula": "100 x (1 - 0.4 x duplicate rows share - 0.4 x missing cells share - 0.2 x invalid cells share)"},
    }


# ---------- mapping ----------
_ROLE_PATTERNS = {
    "revenue": r"revenue|sales|amount|turnover|total|value|income",
    "cost": r"cost|expense|cogs|spend",
    "quantity": r"qty|quantity|units|volume",
    "order_id": r"order|invoice|bill|txn|transaction|receipt",
    "customer": r"customer|client|buyer|party",
    "product": r"product|item|sku|article|goods",
    "category": r"category|segment|type|department|group",
    "region": r"region|state|city|zone|branch|location|area|territory",
}


def auto_mapping(df, dtypes):
    mapping, used = {}, set()
    dates = [c for c in df.columns if dtypes[c] == "date"]
    if dates:
        pref = [c for c in dates if re.search(r"(?i)date|day|time|month", c)]
        mapping["date"] = (pref or dates)[0]
        used.add(mapping["date"])
    for role in ["revenue", "cost", "quantity", "order_id", "customer", "product", "category", "region"]:
        want = ROLE_TYPES.get(role)
        for col in df.columns:
            if col in used:
                continue
            if want and dtypes[col] != want:
                continue
            if not want and role != "order_id" and dtypes[col] != "text":
                continue
            if re.search(_ROLE_PATTERNS[role], col, re.I):
                mapping[role] = col
                used.add(col)
                break
    return mapping


def validate_mapping(mapping, columns, dtypes):
    clean = {}
    for role, col in (mapping or {}).items():
        if col in (None, ""):
            continue
        if role not in ROLES:
            raise DatasetError(f"Unknown column role: {role}.")
        if col not in columns:
            raise DatasetError(f"Column '{col}' does not exist in this dataset.")
        want = ROLE_TYPES.get(role)
        if want and dtypes.get(col) != want:
            raise DatasetError(f"'{col}' is not a {want} column, so it cannot be used as {ROLE_LABELS[role]}.")
        clean[role] = col
    return clean


# ---------- cleaning ----------
DEFAULT_CLEAN_OPTIONS = {"trim_text": True, "drop_duplicates": True, "drop_invalid_rows": True, "fill_missing_labels": True}


def clean_frame(df, dtypes, mapping, options=None):
    """Return (cleaned DataFrame, summary). Never modifies the input frame."""
    opts = {**DEFAULT_CLEAN_OPTIONS, **(options or {})}
    out = df.copy()
    summary = {"rows_before": len(out), "cells_trimmed": 0, "duplicates_removed": 0, "invalid_rows_removed": 0, "labels_filled": 0, "examples": []}

    if opts["trim_text"]:
        for col in out.columns:
            original = out[col].astype(str)
            tidy = original.str.replace(r"\s+", " ", regex=True).str.strip()
            summary["cells_trimmed"] += int((original != tidy).sum())
            out[col] = tidy

    if opts["drop_duplicates"]:
        norm = out.apply(lambda c: c.astype(str).str.strip())
        dup = norm.duplicated()
        summary["duplicates_removed"] = int(dup.sum())
        for _, row in out[dup].head(3).iterrows():
            summary["examples"].append({"reason": "Duplicate row", "row": row.to_dict()})
        out = out[~dup]

    if opts["drop_invalid_rows"]:
        bad = pd.Series(False, index=out.index)
        if mapping.get("revenue") in out.columns:
            bad |= to_number(out[mapping["revenue"]]).isna()
        if mapping.get("date") in out.columns:
            bad |= to_date(out[mapping["date"]]).isna()
        summary["invalid_rows_removed"] = int(bad.sum())
        for _, row in out[bad].head(3).iterrows():
            summary["examples"].append({"reason": "Missing or invalid date/amount", "row": row.to_dict()})
        out = out[~bad]

    if opts["fill_missing_labels"]:
        for role in ("product", "category", "region", "customer"):
            col = mapping.get(role)
            if col in out.columns:
                blank = out[col].astype(str).str.strip() == ""
                summary["labels_filled"] += int(blank.sum())
                out.loc[blank, col] = "Unknown"

    out = out.reset_index(drop=True)
    summary["rows_after"] = len(out)
    return out, summary


# ---------- loading for analytics ----------
def load_typed(dataset):
    """Typed DataFrame of the dataset's current version (cached per version)."""
    version = dataset.current_version
    if version is None:
        raise DatasetError("This dataset has no data.")
    key = f"typed:{version.id}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    with version.file.open("rb") as fh:
        raw = read_normalized(fh)
    dtypes = {c.name: c.dtype for c in dataset.columns.all()}
    typed = typed_frame(raw, {c: dtypes.get(c, "text") for c in raw.columns})
    cache.set(key, typed, 900)
    return typed
