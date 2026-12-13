"""Customer machine learning: RFM segmentation and churn risk.

Both need a mapped customer column. Neither is shown unless the data supports it,
and churn always reports how well the model did on data it was not trained on.
"""
import numpy as np
import pandas as pd

from .engine import AnalyticsError, iso

SEGMENT_NAMES = {
    3: ["Low value / lapsed", "Regular", "Champions"],
    4: ["Low value / lapsed", "Occasional", "Loyal", "Champions"],
    5: ["Low value / lapsed", "Occasional", "Regular", "Loyal", "Champions"],
}
FEATURES = ["recency", "frequency", "freq_recent", "freq_prev", "monetary", "aov", "tenure", "avg_gap"]
FEATURE_LABELS = {
    "recency": "Days since last purchase", "frequency": "Total purchases", "freq_recent": "Purchases in the latest window",
    "freq_prev": "Purchases in the window before", "monetary": "Total spend", "aov": "Average purchase value",
    "tenure": "Days since first purchase", "avg_gap": "Average days between purchases",
}


def customer_frame(df):
    if "customer" not in df:
        raise AnalyticsError("Map a customer column to use customer analytics.", "missing_mapping")
    out = df.dropna(subset=["customer"]).copy()
    out["customer"] = out["customer"].astype(str).str.strip()
    out = out[~out["customer"].str.lower().isin(["", "unknown", "nan", "none"])]
    if out["customer"].nunique() < 2:
        raise AnalyticsError("There are no identifiable customers in this dataset (blank or 'Unknown' names are ignored).", "no_data")
    return out


def snapshot(df, cutoff, horizon):
    """One row per customer using only information available on `cutoff`."""
    d = df[df["date"] <= cutoff]
    g = d.groupby("customer")
    f = pd.DataFrame({"last": g["date"].max(), "first": g["date"].min(), "frequency": g.size(), "monetary": g["revenue"].sum()})
    day = pd.Timedelta(days=1)
    f["recency"] = (cutoff - f["last"]).dt.days
    f["tenure"] = (cutoff - f["first"]).dt.days
    recent = d[d["date"] > cutoff - horizon * day].groupby("customer").size()
    before = d[(d["date"] > cutoff - 2 * horizon * day) & (d["date"] <= cutoff - horizon * day)].groupby("customer").size()
    f["freq_recent"] = recent.reindex(f.index).fillna(0)
    f["freq_prev"] = before.reindex(f.index).fillna(0)
    f["aov"] = f["monetary"] / f["frequency"]
    f["avg_gap"] = f["tenure"] / np.maximum(f["frequency"] - 1, 1)
    return f


def segments(df):
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import StandardScaler

    d = customer_frame(df)
    anchor = d["date"].max()
    t = snapshot(d, anchor, 60)
    if len(t) < 30:
        raise AnalyticsError(f"Segmentation needs at least 30 customers; found {len(t)}.", "insufficient_data")
    X = np.log1p(t[["recency", "frequency", "monetary"]].clip(lower=0))
    Z = StandardScaler().fit_transform(X)
    best = None
    for k in range(3, min(5, len(t) // 10) + 1):
        km = KMeans(n_clusters=k, n_init=10, random_state=0).fit(Z)
        score = silhouette_score(Z, km.labels_)
        if best is None or score > best[0]:
            best = (score, k, km)
    if best is None:
        raise AnalyticsError("Not enough customers to form segments.", "insufficient_data")
    score, k, km = best
    centers = km.cluster_centers_
    value = -centers[:, 0] + centers[:, 1] + centers[:, 2]  # recent, frequent, high spend ranks highest
    order = np.argsort(value)
    names = {int(c): SEGMENT_NAMES[k][i] for i, c in enumerate(order)}
    t = t.assign(cluster=km.labels_)
    total_rev = float(t["monetary"].sum())
    rows = []
    for c in order:
        part = t[t["cluster"] == c]
        rows.append({
            "name": names[int(c)], "customers": int(len(part)), "customer_share_pct": round(len(part) / len(t) * 100, 1),
            "revenue": round(float(part["monetary"].sum()), 2), "revenue_share_pct": round(float(part["monetary"].sum()) / total_rev * 100, 1) if total_rev else 0.0,
            "avg_recency_days": round(float(part["recency"].mean()), 1), "avg_purchases": round(float(part["frequency"].mean()), 1), "avg_spend": round(float(part["monetary"].mean()), 2),
            "examples": [str(i) for i in part.sort_values("monetary", ascending=False).index[:5]],
        })
    rows.reverse()
    return {
        "anchor": iso(anchor), "customers": int(len(t)), "segments": rows, "k": int(k), "silhouette": round(float(score), 3),
        "method": "Customers are described by recency, frequency and spend (log-scaled), then grouped with K-Means. The number of groups (3 to 5) is the one with the best silhouette score.",
        "limitations": ["Segments describe past behaviour. They are not a prediction.", "Customers named blank or 'Unknown' are ignored."],
    }


def _xy(snap, df, cutoff, end, horizon):
    snap = snap[snap["recency"] <= horizon]  # customers active in the last window
    future = set(df[(df["date"] > cutoff) & (df["date"] <= end)]["customer"])
    y = (~snap.index.isin(future)).astype(int)
    return snap[FEATURES], y


def churn(df, horizon=60):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    horizon = int(horizon)
    if not 14 <= horizon <= 180:
        raise AnalyticsError("Choose a churn window between 14 and 180 days.", "bad_horizon")
    d = customer_frame(df)
    anchor, first = d["date"].max(), d["date"].min()
    day = pd.Timedelta(days=1)
    if (anchor - first).days < 4 * horizon:
        raise AnalyticsError(f"Churn prediction needs at least {4 * horizon} days of history for a {horizon}-day window; found {(anchor - first).days}.", "insufficient_data")

    c_train, c_val = anchor - 2 * horizon * day, anchor - horizon * day
    X_tr, y_tr = _xy(snapshot(d, c_train, horizon), d, c_train, c_train + horizon * day, horizon)
    X_va, y_va = _xy(snapshot(d, c_val, horizon), d, c_val, anchor, horizon)
    for name, y in (("training", y_tr), ("validation", y_va)):
        if len(y) < 50 or y.sum() < 5 or (len(y) - y.sum()) < 5:
            raise AnalyticsError(f"Not enough customers with both outcomes (stayed and left) in the {name} period to train a reliable model.", "insufficient_data")

    candidates = {
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced")),
        "random_forest": RandomForestClassifier(n_estimators=250, min_samples_leaf=5, class_weight="balanced_subsample", random_state=0, n_jobs=1),
    }
    scores = {}
    for name, model in candidates.items():
        model.fit(X_tr, y_tr)
        scores[name] = float(roc_auc_score(y_va, model.predict_proba(X_va)[:, 1]))
    best = max(scores, key=scores.get)
    baseline = float(roc_auc_score(y_va, X_va["recency"]))

    proba_va = candidates[best].predict_proba(X_va)[:, 1]
    top = np.argsort(-proba_va)[: max(1, len(proba_va) // 10)]
    base_rate = float(y_va.mean())
    top_precision = float(np.asarray(y_va)[top].mean())

    final = candidates[best].fit(pd.concat([X_tr, X_va]), np.concatenate([y_tr, y_va]))
    now = snapshot(d, anchor, horizon)
    active = now[now["recency"] <= horizon]
    proba = final.predict_proba(active[FEATURES])[:, 1]
    active = active.assign(probability=proba).sort_values("probability", ascending=False)

    if best == "random_forest":
        imp = final.feature_importances_
    else:
        coef = np.abs(final.named_steps["logisticregression"].coef_[0])
        imp = coef / coef.sum()
    factors = sorted(({"feature": FEATURE_LABELS[f], "importance": round(float(v), 3)} for f, v in zip(FEATURES, imp)), key=lambda x: -x["importance"])[:5]

    auc = scores[best]
    reliable = auc >= 0.65
    warning = None
    if not reliable:
        how = "no better than chance" if auc < 0.55 else "only slightly better than chance"
        warning = f"On customers the model had not seen, it ranked who would leave {how} (AUC {auc:.2f}; 0.50 is a coin flip). Do not act on these scores."
    elif auc <= baseline + 0.01:
        warning = "The model is no better than simply ranking by days since last purchase, so that simple rule is just as good."
    return {
        "anchor": iso(anchor), "horizon_days": horizon, "model": best, "reliable": bool(reliable), "warning": warning,
        "metrics": {
            "auc": round(auc, 3), "baseline_recency_auc": round(baseline, 3), "base_churn_rate_pct": round(base_rate * 100, 1),
            "top_decile_churn_rate_pct": round(top_precision * 100, 1), "lift": round(top_precision / base_rate, 2) if base_rate else None,
            "training_customers": int(len(y_tr)), "validation_customers": int(len(y_va)), "models_compared": {k: round(v, 3) for k, v in scores.items()},
        },
        "bands": {"high": int((proba >= 0.7).sum()), "medium": int(((proba >= 0.4) & (proba < 0.7)).sum()), "low": int((proba < 0.4).sum())},
        "already_inactive": int((now["recency"] > horizon).sum()),
        "customers": [
            {"customer": str(i), "probability": round(float(r["probability"]), 3), "recency_days": int(r["recency"]), "purchases": int(r["frequency"]), "recent_purchases": int(r["freq_recent"]), "spend": round(float(r["monetary"]), 2)}
            for i, r in active.head(50).iterrows()
        ],
        "top_factors": factors,
        "method": f"A customer 'churns' if they bought in the last {horizon} days but do not buy in the next {horizon}. The model was trained on one past period and scored on a later one, then refitted on both to rate customers today.",
        "limitations": [
            "Probabilities are model estimates, not facts. Check the validation numbers before acting.",
            "It only rates customers who bought in the last window; others are counted as already inactive.",
            "Customers named blank or 'Unknown' are ignored.",
        ],
    }
