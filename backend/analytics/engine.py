"""Deterministic analytics over an organization's own dataset.

Every number returned by the API is computed here from stored rows. A metric
whose required columns are not mapped is reported as unavailable with the
reason, never estimated.

Relative periods (last 30 days, this month, ...) are anchored to the latest
date in the dataset, so historical uploads still produce meaningful results.
"""
import calendar

import pandas as pd

from datasets.services import ROLES, load_typed

RANGE_LABELS = {
    "today": "Latest day",
    "last_7_days": "Last 7 days",
    "last_30_days": "Last 30 days",
    "this_month": "This month",
    "last_month": "Last month",
    "this_quarter": "This quarter",
    "last_quarter": "Last quarter",
    "this_year": "This year",
    "last_year": "Last year",
    "custom": "Custom range",
    "all": "All time",
}


class AnalyticsError(ValueError):
    def __init__(self, message, code="analytics_error"):
        super().__init__(message)
        self.code = code


def build_frame(dataset):
    mapping = dataset.mapping or {}
    if "date" not in mapping or "revenue" not in mapping:
        raise AnalyticsError("Map a date column and a revenue column for this dataset first (Datasets > column mapping).", "missing_mapping")
    typed = load_typed(dataset)
    cols = {role: typed[mapping[role]] for role in ROLES if role in mapping and mapping[role] in typed.columns}
    if "date" not in cols or "revenue" not in cols:
        raise AnalyticsError("The mapped date or revenue column no longer exists in this dataset.", "missing_mapping")
    df = pd.DataFrame(cols).dropna(subset=["date", "revenue"])
    if df.empty:
        raise AnalyticsError("There are no rows with both a valid date and a valid revenue value.", "no_data")
    df["date"] = df["date"].dt.normalize()
    return df.reset_index(drop=True)


def _month_bounds(year, month):
    first = pd.Timestamp(year, month, 1)
    return first, pd.Timestamp(year, month, calendar.monthrange(year, month)[1])


def _shift_month(ts, delta):
    idx = ts.year * 12 + (ts.month - 1) + delta
    return idx // 12, idx % 12 + 1


def resolve_range(key, anchor, min_date, start=None, end=None):
    key = key or "last_30_days"
    if key not in RANGE_LABELS:
        raise AnalyticsError(f"Unknown date range '{key}'.", "bad_range")
    day = pd.Timedelta(days=1)
    if key == "all":
        s, e, ps, pe = min_date, anchor, None, None
    elif key == "today":
        s = e = anchor
        ps = pe = anchor - day
    elif key in ("last_7_days", "last_30_days"):
        n = 7 if key == "last_7_days" else 30
        s, e = anchor - (n - 1) * day, anchor
        ps, pe = s - n * day, s - day
    elif key == "this_month":
        s, e = anchor.replace(day=1), anchor
        py, pm = _shift_month(anchor, -1)
        ps, last = _month_bounds(py, pm)
        pe = min(ps + (e - s), last)
    elif key == "last_month":
        py, pm = _shift_month(anchor, -1)
        s, e = _month_bounds(py, pm)
        qy, qm = _shift_month(anchor, -2)
        ps, pe = _month_bounds(qy, qm)
    elif key == "this_quarter":
        q_month = 3 * ((anchor.month - 1) // 3) + 1
        s, e = pd.Timestamp(anchor.year, q_month, 1), anchor
        py, pm = _shift_month(s, -3)
        ps = pd.Timestamp(py, pm, 1)
        pe = min(ps + (e - s), s - day)
    elif key == "last_quarter":
        q_month = 3 * ((anchor.month - 1) // 3) + 1
        this_q = pd.Timestamp(anchor.year, q_month, 1)
        py, pm = _shift_month(this_q, -3)
        s, e = pd.Timestamp(py, pm, 1), this_q - day
        qy, qm = _shift_month(s, -3)
        ps = pd.Timestamp(qy, qm, 1)
        pe = s - day
    elif key == "last_year":
        s, e = pd.Timestamp(anchor.year - 1, 1, 1), pd.Timestamp(anchor.year - 1, 12, 31)
        ps, pe = pd.Timestamp(anchor.year - 2, 1, 1), pd.Timestamp(anchor.year - 2, 12, 31)
    elif key == "this_year":
        s, e = pd.Timestamp(anchor.year, 1, 1), anchor
        ps = pd.Timestamp(anchor.year - 1, 1, 1)
        pe = min(ps + (e - s), pd.Timestamp(anchor.year - 1, 12, 31))
    else:  # custom
        try:
            s, e = pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize()
        except (ValueError, TypeError):
            raise AnalyticsError("Enter a valid start and end date for the custom range.", "bad_range")
        if pd.isna(s) or pd.isna(e) or e < s:
            raise AnalyticsError("The end date must be on or after the start date.", "bad_range")
        n = (e - s).days + 1
        ps, pe = s - n * day, s - day
    return {"key": key, "label": RANGE_LABELS[key], "start": s, "end": e, "prev_start": ps, "prev_end": pe}


def between(df, start, end):
    if start is None or end is None:
        return df.iloc[0:0]
    return df[(df["date"] >= start) & (df["date"] <= end)]


def make_period(df, key, start=None, end=None):
    r = resolve_range(key, df["date"].max(), df["date"].min(), start, end)
    r["anchor"] = df["date"].max()
    r["granularity"] = "month" if (r["end"] - r["start"]).days > 92 else "day"
    return r


def iso(ts):
    return None if ts is None or pd.isna(ts) else ts.date().isoformat()


def period_json(p):
    return {
        "key": p["key"],
        "label": p["label"],
        "start": iso(p["start"]),
        "end": iso(p["end"]),
        "previous_start": iso(p["prev_start"]),
        "previous_end": iso(p["prev_end"]),
        "anchor": iso(p["anchor"]),
        "granularity": p["granularity"],
        "note": "Relative periods end on the latest date in your data.",
    }


# ---------- measures ----------
def measures(sub):
    revenue = float(sub["revenue"].sum()) if len(sub) else 0.0
    out = {"revenue": revenue, "rows": int(len(sub))}
    out["orders"] = int(sub["order_id"].nunique()) if "order_id" in sub else int(len(sub))
    out["customers"] = int(sub["customer"].nunique()) if "customer" in sub else None
    if "cost" in sub:
        cost = float(sub["cost"].fillna(0).sum())
        out["cost"], out["profit"] = cost, revenue - cost
    else:
        out["cost"] = out["profit"] = None
    out["aov"] = revenue / out["orders"] if out["orders"] else None
    return out


def pct_change(cur, prev):
    if cur is None or prev is None or prev == 0:
        return None
    return round((cur - prev) / abs(prev) * 100, 2)


def kpi_list(cur, prev, has):
    def item(key, label, fmt, value, previous, available=True, reason=None, note=None, change=None):
        return {
            "key": key, "label": label, "format": fmt, "value": value, "previous": previous,
            "change_pct": pct_change(value, previous) if change is None else change,
            "available": available, "reason": reason, "note": note,
        }

    no_cost = "Map a cost / expense column to see this."
    revenue_change = pct_change(cur["revenue"], prev["revenue"]) if prev["rows"] else None
    return [
        item("total_revenue", "Total revenue", "number", cur["revenue"], prev["revenue"] if prev["rows"] else None),
        item("net_profit", "Net profit", "number", cur["profit"], prev["profit"] if prev["rows"] else None, has("cost"), None if has("cost") else no_cost),
        item("total_expenses", "Total expenses", "number", cur["cost"], prev["cost"] if prev["rows"] else None, has("cost"), None if has("cost") else no_cost),
        item("total_orders", "Total orders", "integer", cur["orders"], prev["orders"] if prev["rows"] else None, True, None, None if has("order_id") else "Counting rows, because no order ID column is mapped."),
        item("total_customers", "Total customers", "integer", cur["customers"], prev["customers"] if prev["rows"] else None, has("customer"), None if has("customer") else "Map a customer column to see this."),
        item("growth_rate", "Growth rate", "percent", revenue_change, None, revenue_change is not None, None if revenue_change is not None else "Needs revenue in the previous period to compare with.", change=None),
        item("conversion_rate", "Conversion rate", "percent", None, None, False, "Needs visitor or lead data, which sales datasets do not contain."),
        item("avg_order_value", "Average order value", "number", cur["aov"], prev["aov"] if prev["rows"] else None),
    ]


def series_for(sub, start, end, gran, with_cost):
    freq = "M" if gran == "month" else "D"
    cols = ["revenue"] + (["cost"] if with_cost else [])
    full = pd.period_range(start.to_period(freq), end.to_period(freq), freq=freq)
    grouped = sub.groupby(sub["date"].dt.to_period(freq))[cols].sum().reindex(full, fill_value=0) if len(sub) else pd.DataFrame(0.0, index=full, columns=cols)
    return [str(p) for p in full], grouped


def breakdown(df, role, start, end, prev_start, prev_end, limit=10):
    """Revenue (and profit/orders when available) per value of one dimension, with previous-period comparison."""
    if role not in df:
        return None
    cur, prev = between(df, start, end), between(df, prev_start, prev_end)
    g = cur.groupby(role)
    table = pd.DataFrame({"revenue": g["revenue"].sum(), "rows": g.size()})
    table["orders"] = g["order_id"].nunique() if "order_id" in cur else table["rows"]
    if "cost" in cur:
        table["profit"] = g["revenue"].sum() - g["cost"].sum()
    table["previous_revenue"] = prev.groupby(role)["revenue"].sum().reindex(table.index)
    total = table["revenue"].sum()
    table = table.sort_values("revenue", ascending=False).head(limit)
    rows = []
    for name, r in table.iterrows():
        prev_rev = None if pd.isna(r["previous_revenue"]) else float(r["previous_revenue"])
        rows.append({
            "name": str(name),
            "revenue": float(r["revenue"]),
            "share_pct": round(float(r["revenue"]) / total * 100, 2) if total else 0.0,
            "orders": int(r["orders"]),
            "profit": float(r["profit"]) if "profit" in r else None,
            "previous_revenue": prev_rev,
            "change_pct": pct_change(float(r["revenue"]), prev_rev),
        })
    return rows


def dashboard(dataset, key, start=None, end=None):
    df = build_frame(dataset)
    p = make_period(df, key, start, end)
    cur, prev = between(df, p["start"], p["end"]), between(df, p["prev_start"], p["prev_end"])
    has = lambda role: role in df
    kpis = kpi_list(measures(cur), measures(prev), has)

    labels, now = series_for(cur, p["start"], p["end"], p["granularity"], has("cost"))
    _, before = series_for(prev, p["prev_start"], p["prev_end"], p["granularity"], has("cost")) if p["prev_start"] is not None else ([], None)
    prev_values = [] if before is None else [float(v) for v in before["revenue"]]
    prev_values = (prev_values + [None] * len(labels))[: len(labels)]
    series = {"labels": labels, "revenue": [float(v) for v in now["revenue"]], "previous_revenue": prev_values}
    if has("cost"):
        series["expenses"] = [float(v) for v in now["cost"]]
        series["profit"] = [float(a - b) for a, b in zip(now["revenue"], now["cost"])]

    customer_growth = None
    if has("customer"):
        first_seen = df.groupby("customer")["date"].min()
        freq = "M" if p["granularity"] == "month" else "W"
        full = pd.period_range(p["start"].to_period(freq), p["end"].to_period(freq), freq=freq)
        inp = df[(df["date"] >= p["start"]) & (df["date"] <= p["end"])].copy()
        inp["_b"] = inp["date"].dt.to_period(freq)
        inp["_first"] = inp["customer"].map(first_seen).dt.to_period(freq)
        buyers = inp.groupby("_b")["customer"].nunique().reindex(full, fill_value=0)
        newb = inp[inp["_first"] == inp["_b"]].groupby("_b")["customer"].nunique().reindex(full, fill_value=0)
        before_count = int((first_seen < p["start"]).sum())
        new_all = first_seen.dt.to_period(freq).value_counts().reindex(full, fill_value=0)
        label = (lambda x: str(x.start_time.date())) if freq == "W" else str
        customer_growth = {
            "labels": [label(x) for x in full],
            "new": [int(v) for v in newb],
            "returning": [int(t - n) for t, n in zip(buyers, newb)],
            "total": [int(before_count + c) for c in new_all.cumsum()],
            "bucket": "month" if freq == "M" else "week",
        }

    from .insights import build_insights

    alerts = [i for i in build_insights(df, p) if i["severity"] in ("critical", "warning")][:5]
    return {
        "period": period_json(p),
        "kpis": kpis,
        "series": series,
        "customer_growth": customer_growth,
        "top_products": breakdown(df, "product", p["start"], p["end"], p["prev_start"], p["prev_end"]),
        "categories": breakdown(df, "category", p["start"], p["end"], p["prev_start"], p["prev_end"]),
        "regions": breakdown(df, "region", p["start"], p["end"], p["prev_start"], p["prev_end"]),
        "top_customers": breakdown(df, "customer", p["start"], p["end"], p["prev_start"], p["prev_end"]),
        "alerts": alerts,
        "rows_in_period": int(len(cur)),
        "available_roles": [r for r in ROLES if r in df],
    }
