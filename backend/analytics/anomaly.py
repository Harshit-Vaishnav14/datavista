"""Unusual-day detection.

Daily totals are compared with what is normal for that weekday (a Monday is judged against other
Mondays), using a robust z-score (median / MAD). An IsolationForest on the same
features must agree before a day is reported, so a single method's quirk does not create an alert.
Refuses with fewer than 28 days of history. Findings are statistical: they say a day was unusual,
not why it happened.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from . import engine

MIN_DAYS = 28


def detect(df, metric="revenue", start=None, end=None):
    if metric not in df:
        raise engine.AnalyticsError(f"The dataset has no mapped {metric} column.", "missing_mapping")
    daily = df.groupby(df["date"].dt.normalize())[metric].sum()
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), freq="D"), fill_value=0.0)
    if len(daily) < MIN_DAYS:
        raise engine.AnalyticsError(f"At least {MIN_DAYS} days of history are needed to tell what is unusual; this data has {len(daily)}.", "insufficient_data")
    s = daily.astype(float)
    dow = s.index.dayofweek
    expected = s.groupby(dow).transform("median")
    resid = s - expected
    mad = resid.groupby(dow).transform(lambda x: np.median(np.abs(x - np.median(x))))
    scale = (1.4826 * mad).replace(0, np.nan).fillna(resid.std() or 1.0)
    z = resid / scale
    feats = np.column_stack([z.values, (s / expected.replace(0, np.nan)).fillna(1.0).values])
    iso = IsolationForest(n_estimators=200, contamination="auto", random_state=7).fit(feats)
    iso_flag = iso.predict(feats) == -1
    flag = (np.abs(z.values) >= 3.5) & iso_flag
    out = []
    for i in np.where(flag)[0]:
        day = s.index[i]
        if start is not None and (day < start or day > end):
            continue
        exp, act = float(expected.iloc[i]), float(s.iloc[i])
        pct = (act - exp) / exp * 100 if exp else None
        out.append({"date": engine.iso(day), "actual": round(act, 2), "expected": round(exp, 2), "change_pct": None if pct is None else round(pct, 1), "direction": "high" if act > exp else "low", "z": round(float(z.iloc[i]), 1)})
    out.sort(key=lambda r: -abs(r["z"]))
    return {
        "metric": metric,
        "days_checked": int(len(s)),
        "anomalies": out[:15],
        "series": {"labels": [engine.iso(d) for d in s.index], "values": [round(float(v), 2) for v in s.values], "expected": [round(float(v), 2) for v in expected.values]},
        "method": "Each day is compared with the typical value for the same weekday (robust z-score). An IsolationForest must also flag the day.",
        "limitations": ["This shows that a day was unusual, not why. Check for data-entry errors, one-off bulk orders, closures or promotions.", f"Based on {len(s)} days of history."],
    }
