"""Forecasting with honest limits.

Three models compete on a rolling-origin backtest (they are repeatedly fitted on
the past and asked to predict periods they have not seen):
  * linear trend
  * damped Holt-Winters (with seasonality when two full seasons exist)
  * hybrid: linear trend + Random Forest on lagged residuals and season position
The model with the lowest backtest error forecasts the future. Forecasting is
refused when there is too little history, and the error is always reported.
"""
import warnings

import numpy as np
import pandas as pd
from scipy import stats

from .engine import AnalyticsError

MIN_POINTS = {"M": 6, "D": 30}
METRICS = {"revenue": "revenue", "expenses": "cost", "orders": None, "quantity": "quantity"}
MODEL_LABELS = {"linear_trend": "Linear trend", "holt_winters": "Holt-Winters", "random_forest_hybrid": "Random Forest hybrid"}


def history_series(df, metric):
    if metric not in METRICS:
        raise AnalyticsError(f"Cannot forecast '{metric}'. Choose revenue, expenses, orders or quantity.", "bad_metric")
    col = METRICS[metric]
    span = (df["date"].max() - df["date"].min()).days
    freq = "M" if span >= 180 else "D"
    if metric == "orders":
        s = df.groupby(df["date"].dt.to_period(freq))["order_id"].nunique() if "order_id" in df else df.groupby(df["date"].dt.to_period(freq)).size()
    else:
        if col not in df:
            raise AnalyticsError(f"Map a {'cost' if col == 'cost' else col} column to forecast {metric}.", "missing_mapping")
        s = df.groupby(df["date"].dt.to_period(freq))[col].sum()
    s = s.reindex(pd.period_range(s.index.min(), s.index.max(), freq=freq), fill_value=0).astype(float)
    if freq == "M":  # an unfinished last month would drag the trend down
        last = df["date"].max()
        if last.day < last.days_in_month - 2 and len(s) > 1:
            s = s.iloc[:-1]
    return s, freq


# ---------- models: each returns point predictions for the next h periods ----------
def _linear_fit(y, h, conf):
    n = len(y)
    t = np.arange(n)
    slope, intercept, r, _, _ = stats.linregress(t, y)
    resid = y - (intercept + slope * t)
    s = np.sqrt((resid ** 2).sum() / max(n - 2, 1))
    tcrit = stats.t.ppf((1 + conf) / 2, max(n - 2, 1))
    tf = np.arange(n, n + h)
    sxx = ((t - t.mean()) ** 2).sum()
    pred = intercept + slope * tf
    se = s * np.sqrt(1 + 1 / n + (tf - t.mean()) ** 2 / sxx)
    return pred, pred - tcrit * se, pred + tcrit * se, float(r ** 2)


def _linear(y, h):
    if len(y) < 3:
        raise ValueError("too short")
    return _linear_fit(np.asarray(y, float), h, 0.9)[0]


def _holt(y, h, season):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    y = np.asarray(y, float)
    if len(y) < 6:
        raise ValueError("too short")
    seasonal = "add" if len(y) >= 2 * season else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(y, trend="add", damped_trend=True, seasonal=seasonal, seasonal_periods=season if seasonal else None, initialization_method="estimated").fit()
        return np.asarray(fit.forecast(h))


def _hybrid_rf(y, h, season):
    from sklearn.ensemble import RandomForestRegressor

    y = np.asarray(y, float)
    n = len(y)
    lags = max(2, min(season, n // 3))
    if n - lags < 8:
        raise ValueError("too short")
    t = np.arange(n)
    slope, intercept = np.polyfit(t, y, 1)
    resid = y - (intercept + slope * t)

    def feats(window, idx):
        pos = idx % season
        return list(window) + [np.sin(2 * np.pi * pos / season), np.cos(2 * np.pi * pos / season)]

    X = np.array([feats(resid[i - lags:i], i) for i in range(lags, n)])
    rf = RandomForestRegressor(n_estimators=200, min_samples_leaf=2, random_state=0).fit(X, resid[lags:])
    hist, out = list(resid), []
    for i in range(h):
        idx = n + i
        r_hat = float(rf.predict([feats(hist[-lags:], idx)])[0])
        hist.append(r_hat)
        out.append(intercept + slope * idx + r_hat)
    return np.asarray(out)


def _backtest(fn, y, step, origins):
    """Pooled actuals and predictions over rolling origins. Raises if the model cannot fit any fold."""
    actual, pred = [], []
    for o in origins:
        p = fn(y[:o], step)
        actual.extend(y[o:o + step])
        pred.extend(p)
    return np.asarray(actual), np.asarray(pred)


def _errors(actual, predicted):
    mae = float(np.mean(np.abs(actual - predicted)))
    nz = actual != 0
    mape = float(np.mean(np.abs((actual[nz] - predicted[nz]) / actual[nz])) * 100) if nz.any() else None
    return round(mae, 2), None if mape is None else round(mape, 2)


def forecast(df, metric="revenue", periods=3, confidence=0.9):
    series, freq = history_series(df, metric)
    need = MIN_POINTS[freq]
    unit = "months" if freq == "M" else "days"
    if len(series) < need:
        raise AnalyticsError(f"Not enough history to forecast: {len(series)} {unit} of data found, at least {need} are needed.", "insufficient_data")
    if series.nunique() < 2:
        raise AnalyticsError("The history is constant, so there is no trend to forecast.", "insufficient_data")
    periods = int(max(1, min(int(periods), 12 if freq == "M" else 60)))
    y = series.to_numpy()
    n = len(y)
    season = 12 if freq == "M" else 7

    models = {
        "linear_trend": _linear,
        "holt_winters": lambda a, h: _holt(a, h, season),
        "random_forest_hybrid": lambda a, h: _hybrid_rf(a, h, season),
    }
    step = max(1, min(periods, n // 8))
    origins = [o for o in (n - 3 * step, n - 2 * step, n - step) if o >= 3]
    results = {}
    for name, fn in models.items():
        try:
            a, p = _backtest(fn, y, step, origins)
            mae, mape = _errors(a, p)
            results[name] = {"mae": mae, "mape_pct": mape, "errors": a - p}
        except Exception:
            continue  # a model that cannot be fitted on the earlier history is simply not in the contest
    if not results:
        raise AnalyticsError("The history is too short to test any model, so no forecast is shown.", "insufficient_data")
    best = min(results, key=lambda k: results[k]["mae"])

    z = stats.norm.ppf((1 + confidence) / 2)
    if best == "linear_trend":
        pred, lo, hi, r2 = _linear_fit(y, periods, confidence)
    else:
        pred = models[best](y, periods)
        errs = results[best]["errors"]
        sd = float(np.std(errs, ddof=1)) if len(errs) > 1 else float(np.mean(np.abs(errs)))
        width = z * sd * np.sqrt(np.maximum(1, np.arange(1, periods + 1) / step))
        lo, hi = pred - width, pred + width
        r2 = float(stats.linregress(np.arange(n), y).rvalue ** 2)
    pred, lo = np.maximum(pred, 0), np.maximum(lo, 0)
    hi = np.maximum(hi, pred)

    last = series.index[-1]
    future = [str(last + i) for i in range(1, periods + 1)]
    chosen = results[best]
    return {
        "metric": metric,
        "granularity": "month" if freq == "M" else "day",
        "history": {"labels": [str(i) for i in series.index], "values": [round(float(v), 2) for v in y]},
        "forecast": [{"period": f, "value": round(float(v), 2), "lower": round(float(a), 2), "upper": round(float(b), 2)} for f, v, a, b in zip(future, pred, lo, hi)],
        "confidence": confidence,
        "model": best,
        "metrics": {"holdout_points": int(len(chosen["errors"])), "mae": chosen["mae"], "mape_pct": chosen["mape_pct"], "trend_r2": round(r2, 3), "backtest_folds": len(origins), "backtest_step": step},
        "models_compared": [{"model": k, "mae": v["mae"], "mape_pct": v["mape_pct"]} for k, v in sorted(results.items(), key=lambda kv: kv[1]["mae"])],
        "assumptions": [
            f"Based on {n} {unit} of your own history.",
            "Assumes the recent pattern continues; prices, promotions and seasons can change it.",
            "Seasonality is only learned when at least two full seasons of history exist.",
        ],
        "limitations": [
            f"Models were scored on {len(origins)} rolling tests, each predicting {step} {unit} the model had not seen. The reported error comes from those tests, so treat it as a guide.",
            "Intervals are approximate and widen further from today.",
            "With short history the simple linear trend often wins; machine learning needs more data to help.",
        ],
    }
