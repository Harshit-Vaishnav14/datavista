"""The assistant's analysis tools.

The assistant never writes SQL and never invents numbers. A question is mapped
to one of a fixed set of tools; each tool runs a vetted calculation over the
caller's own dataset and the answer is built only from what it returns. If no
tool fits, or the needed columns are missing, the assistant says so.
"""
import re

import pandas as pd

from analytics import anomaly, engine, forecast as fc, insights as ins, ml

EXAMPLES = [
    "What was our total revenue last month?",
    "Which product generated the highest profit?",
    "Which region performed best?",
    "Compare this quarter with the previous quarter.",
    "Show our top 10 customers.",
    "Why did our sales decrease?",
    "What are the major business trends?",
    "Which products have declining sales?",
    "Forecast revenue for the next 3 months.",
    "Which customers are likely to churn?",
    "Show our customer segments.",
    "What are the biggest problems in this business?",
    "What should I improve to increase revenue?",
    "Give me a summary of my business.",
    "Which month and weekday sell the most?",
    "Were there any unusual days?",
    "What is my profit margin?",
]

PERIOD_PATTERNS = [
    (r"last\s+7\s+days|past\s+week|last\s+week", "last_7_days"),
    (r"last\s+30\s+days|past\s+month", "last_30_days"),
    (r"last\s+quarter|previous\s+quarter", "last_quarter"),
    (r"this\s+quarter|current\s+quarter", "this_quarter"),
    (r"last\s+month|previous\s+month", "last_month"),
    (r"this\s+month|current\s+month", "this_month"),
    (r"last\s+year|previous\s+year", "last_year"),
    (r"this\s+year|current\s+year|year\s+to\s+date|ytd", "this_year"),
    (r"\btoday\b|latest\s+day", "today"),
    (r"all\s+time|overall|ever|so\s+far", "all"),
]
DIMENSIONS = {"product": r"product|item|sku", "customer": r"customer|client|buyer", "region": r"region|state|city|zone|branch|area", "category": r"category|categories|segment"}
METRIC_WORDS = [
    ("profit", r"profit|margin"),
    ("cost", r"expense|cost|spend"),
    ("aov", r"average order|aov|order value"),
    ("orders", r"orders?|invoices?|transactions?"),
    ("customers", r"how many customers|number of customers|total customers|customers count"),
    ("revenue", r"revenue|sales|turnover|income|sold|selling|sell"),
]
METRIC_LABEL = {"margin": "profit margin", "revenue": "revenue", "profit": "profit", "cost": "expenses", "orders": "orders", "customers": "customers", "aov": "average order value"}


def detect_period(q):
    for pattern, key in PERIOD_PATTERNS:
        if re.search(pattern, q):
            return key
    return None


def detect_metric(q):
    for key, pattern in METRIC_WORDS:
        if re.search(pattern, q):
            return key
    return None


def detect_dimension(q):
    for key, pattern in DIMENSIONS.items():
        if re.search(pattern, q):
            return key
    return None


def classify(question, last=None):
    """Map free text to (tool, params). Returns (None, {}) when nothing fits."""
    q = question.lower().strip()
    period = detect_period(q)
    metric = detect_metric(q)
    dim = detect_dimension(q)

    if re.fullmatch(r"(hi+|hello+|hey+|namaste|help|what can you do\??|how does this work\??)[!. ]*", q) or re.search(r"what can you (do|answer)|how can you help|\bhelp me\b$", q):
        return "help", {}
    if re.search(r"unusual|anomal|outlier|spike|strange|abnormal|odd (day|sales)", q):
        return "anomalies", {"metric": "revenue"}
    if re.search(r"best (month|day|weekday)|worst (month|day|weekday)|which (month|day|weekday)|busiest|slowest|peak", q):
        return "best_period", {}
    if re.search(r"summary|summari[sz]e|overview|how is (my|the|our) business|business (health|status)|at a glance|how am i doing|how are we doing", q):
        return "overview", {"period": period or "last_30_days"}
    if re.search(r"margin", q) and "cost" not in q.split():
        return "total_metric", {"metric": "margin", "period": period or "last_30_days"}
    if re.search(r"biggest problems?|main problems?|problems? in|weak(ness|est)|what.s wrong|risks?\b|issues?\b", q) and not dim:
        return "business_problems", {"period": period or "last_30_days"}
    if re.search(r"improve|increase (my |our |the )?(revenue|sales|profit)|grow (my |our |the )?(revenue|sales|business)|boost|what should i do", q):
        return "improve_revenue", {"period": period or "last_30_days"}
    if re.search(r"churn|at.risk|likely to (leave|stop)|stop buying|lose customers", q):
        return "churn", {}
    if re.search(r"segment|rfm|cluster|champion|loyal customers", q):
        return "segments", {}
    if re.search(r"forecast|predict|projection|will be|next\s+\d*\s*(month|day|week)s?", q):
        n = re.search(r"next\s+(\d+)", q)
        which = "expenses" if re.search(r"expense|cost", q) else "orders" if re.search(r"orders", q) else "revenue"
        return "forecast", {"metric": which, "periods": int(n.group(1)) if n else 3}
    if re.search(r"compare|versus|\bvs\b|against|compared", q):
        return "compare_periods", {"period": period or ("this_quarter" if "quarter" in q else "this_month")}
    if re.search(r"\bwhy\b|reason|cause|what happened|explain", q) or (re.search(r"decreas|declin|drop|fell|fall|down|lower", q) and not dim):
        return "explain_change", {"period": period or "last_30_days"}
    if re.search(r"declin|decreas|dropp|falling|worsen", q) and dim in (None, "product"):
        return "declining_products", {"period": period or "last_30_days"}
    if re.search(r"trend|insight|pattern|overview|summary|anomal|unusual", q):
        return "trends", {"period": period or "last_30_days"}
    if dim and re.search(r"top|best|highest|most|biggest|largest|leading|worst|lowest|least|weakest|performed|performing|rank", q):
        n = re.search(r"top\s*(\d+)", q)
        worst = bool(re.search(r"worst|lowest|least|weakest", q))
        singular = bool(re.search(r"\bwhich\b|\bwho\b", q)) and not n
        return "rank", {"dimension": dim, "metric": metric if metric in ("revenue", "profit", "orders") else "revenue", "n": int(n.group(1)) if n else (1 if singular else 5), "ascending": worst, "period": period or "all"}
    if metric:
        return "total_metric", {"metric": metric, "period": period or "last_30_days"}
    if last and period:  # follow-up such as "and last month?"
        return last["tool"], {**last["params"], "period": period}
    return None, {}


def _period(df, key):
    return engine.make_period(df, key)


def _fmt(v):
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.2f}"


def _span(p):
    return f"{engine.iso(p['start'])} to {engine.iso(p['end'])}"


def run_tool(tool, params, df):
    if tool == "total_metric":
        return total_metric(df, params)
    if tool == "rank":
        return rank(df, params)
    if tool == "compare_periods":
        return compare_periods(df, params)
    if tool == "explain_change":
        return explain_change(df, params)
    if tool == "declining_products":
        return declining_products(df, params)
    if tool == "trends":
        return trends(df, params)
    if tool == "forecast":
        return forecast_tool(df, params)
    if tool == "churn":
        return churn_tool(df, params)
    if tool == "segments":
        return segments_tool(df, params)
    if tool == "help":
        return help_tool(df, params)
    if tool == "anomalies":
        return anomalies_tool(df, params)
    if tool == "best_period":
        return best_period_tool(df, params)
    if tool == "overview":
        return overview_tool(df, params)
    if tool == "business_problems":
        return problems_tool(df, params)
    if tool == "improve_revenue":
        return improve_tool(df, params)
    raise ValueError(tool)


TOOL_NAMES = {"total_metric", "rank", "compare_periods", "explain_change", "declining_products", "trends", "forecast", "churn", "segments", "business_problems", "improve_revenue", "anomalies", "best_period", "overview", "help"}
PERIOD_KEYS = {k for _, k in PERIOD_PATTERNS} | {"custom"}


def _insights_for(df, params):
    p = _period(df, params["period"])
    return p, ins.build_insights(df, p)


def problems_tool(df, params):
    p, items = _insights_for(df, params)
    bad = [i for i in items if i["severity"] in ("critical", "warning")]
    if not bad:
        return {"status": "answered", "answer": f"No significant problems were detected for {p['label'].lower()} ({_span(p)}). The checks cover revenue change, expense share, concentration, declining products, unusual days and returning customers.", "period": engine.period_json(p), "insights": [], "table": {"columns": ["Severity", "Problem", "Why it matters"], "rows": []}}
    text = f"{len(bad)} problem(s) found for {p['label'].lower()} ({_span(p)}). The most serious: {bad[0]['title']}."
    return {"status": "answered", "answer": text, "period": engine.period_json(p), "insights": bad, "table": {"columns": ["Severity", "Problem", "Why it matters"], "rows": [[i["severity"], i["title"], i["why_it_matters"]] for i in bad]}}


def improve_tool(df, params):
    p, items = _insights_for(df, params)
    acts = [i for i in items if i["severity"] != "positive"]
    if not acts:
        return {"status": "answered", "answer": f"Nothing in the data points to an urgent revenue problem for {p['label'].lower()} ({_span(p)}). Keep monitoring trends and the forecast.", "period": engine.period_json(p), "insights": [], "table": {"columns": ["Priority", "Action", "Based on"], "rows": []}}
    text = f"{len(acts)} action(s) are supported by your data for {p['label'].lower()} ({_span(p)}). First: {acts[0]['suggested_action']}"
    return {"status": "answered", "answer": text, "period": engine.period_json(p), "insights": acts, "table": {"columns": ["Priority", "Action", "Based on"], "rows": [[n + 1, i["suggested_action"], i["title"]] for n, i in enumerate(acts)]}}


RECOMMEND = {
    "total_metric": "Compare with a previous period or break it down by product or region to see what drives it.",
    "rank": "Look at what the leaders do differently and what is holding the weakest back.",
    "compare_periods": "Ask why it changed to see which products and regions moved most.",
    "explain_change": "Check the largest movers for stock, pricing or customer issues.",
    "declining_products": "Investigate availability, price and demand for each declining product.",
    "forecast": "Plan stock and cash around the lower and upper range, not only the central line.",
    "churn": "Contact the highest-risk customers with an offer or reminder before they leave.",
    "segments": "Treat each segment differently: reward champions, win back at-risk customers.",
}


def structure(response, tool, df, dataset, params=None):
    """Wrap a verified tool result in the standard answer layout. Nothing here is generated: it is copied or derived from the result."""
    if response.get("status") != "answered":
        return response
    table = response.get("table") or {}
    items = response.get("insights") or []
    recs = [i["suggested_action"] for i in items] or [RECOMMEND.get(tool, "")]
    mapping = dataset.mapping or {}
    limits = []
    if tool in ("forecast", "churn", "segments") or items:
        limits = [i["limitations"] for i in items[:1]]
    limits += response.get("limitations_extra", [])
    if tool == "forecast":
        limits.append("A forecast extends past patterns and cannot foresee new events; see the validation error shown.")
    if tool == "churn":
        limits.append("Churn chances are statistical estimates validated on a later period; check the reported model quality.")
    rows = len(df)
    conf = "high" if rows >= 200 else "medium" if rows >= 50 else "low"
    response.update(
        {
            "direct_answer": response["answer"],
            "supporting_figures": table,
            "data_used": {"dataset": dataset.name, "rows": rows, "columns": mapping, "latest_date": engine.iso(df["date"].max())},
            "explanation": "Calculated directly from the rows of your dataset by a fixed analysis; no figure is estimated by a language model." if tool != "forecast" else "Chosen by back-testing three forecasting models on your own history and keeping the most accurate.",
            "recommendations": [r for r in recs if r][:4],
            "limitations": [l for l in limits if l],
            "confidence": conf,
        }
    )
    return response


def unavailable(text):
    return {"status": "unavailable", "answer": text}


def total_metric(df, params):
    metric = params["metric"]
    p = _period(df, params["period"])
    cur, prev = engine.between(df, p["start"], p["end"]), engine.between(df, p["prev_start"], p["prev_end"])
    mc, mp = engine.measures(cur), engine.measures(prev)
    key = {"cost": "cost"}.get(metric, metric)
    value = mc.get(key)
    if metric == "margin":
        rev, prof = mc.get("revenue"), mc.get("profit")
        value = (prof / rev * 100) if rev and prof is not None else None
    if value is None:
        needed = {"profit": "a cost / expense column", "cost": "a cost / expense column", "customers": "a customer column"}.get(metric, "the needed column")
        return unavailable(f"I can't calculate {METRIC_LABEL[metric]} because this dataset has no mapped {needed}. Map it under Datasets and ask again.")
    if cur.empty:
        return unavailable(f"There is no data for {p['label'].lower()} ({_span(p)}). The latest date in your data is {engine.iso(p['anchor'])}.")
    suffix = "%" if metric == "margin" else ""
    text = f"{METRIC_LABEL[metric].capitalize()} for {p['label'].lower()} ({_span(p)}) was {_fmt(value)}{suffix}."
    prev_value = mp.get(key) if len(prev) else None
    change = engine.pct_change(value, prev_value)
    if change is not None:
        text += f" That is {'up' if change >= 0 else 'down'} {abs(change):.1f}% from {_fmt(prev_value)} in the previous period."
    return {"status": "answered", "answer": text, "period": engine.period_json(p), "table": {"columns": ["Measure", "Value"], "rows": [[METRIC_LABEL[metric].capitalize(), round(float(value), 2)]]}}


def rank(df, params):
    role, metric, n, asc = params["dimension"], params["metric"], params["n"], params["ascending"]
    if role not in df:
        return unavailable(f"I can't rank by {role} because no {role} column is mapped for this dataset.")
    if metric == "profit" and "cost" not in df:
        return unavailable("I can't rank by profit because no cost / expense column is mapped. I can rank by revenue instead.")
    p = _period(df, params["period"])
    cur = engine.between(df, p["start"], p["end"])
    if cur.empty:
        return unavailable(f"There is no data for {p['label'].lower()} ({_span(p)}).")
    g = cur.groupby(role)
    if metric == "profit":
        values = g["revenue"].sum() - g["cost"].fillna(0).sum() if False else g["revenue"].sum() - g["cost"].sum()
    elif metric == "orders":
        values = g["order_id"].nunique() if "order_id" in cur else g.size()
    else:
        values = g["revenue"].sum()
    values = values.sort_values(ascending=asc).head(max(1, min(n, 25)))
    total = float(({"profit": cur["revenue"].sum() - (cur["cost"].sum() if "cost" in cur else 0), "orders": len(cur)}).get(metric, cur["revenue"].sum()))
    rows = [[str(k), round(float(v), 2), round(float(v) / total * 100, 1) if total else None] for k, v in values.items()]
    word = "lowest" if asc else "highest"
    if len(rows) == 1:
        text = f"The {role} with the {word} {metric} for {p['label'].lower()} ({_span(p)}) is {rows[0][0]} with {_fmt(rows[0][1])}."
    else:
        text = f"Top {len(rows)} {role}s by {metric} for {p['label'].lower()} ({_span(p)}): " + ", ".join(f"{r[0]} ({_fmt(r[1])})" for r in rows[:5]) + ("." if len(rows) <= 5 else ", and more in the table.")
    return {"status": "answered", "answer": text, "period": engine.period_json(p), "table": {"columns": [role.capitalize(), metric.capitalize(), "Share %"], "rows": rows}, **({"chart": {"type": "bar", "labels": [r[0] for r in rows], "values": [r[1] for r in rows], "label": metric.capitalize()}} if len(rows) > 1 else {})}


def compare_periods(df, params):
    p = _period(df, params["period"])
    if p["prev_start"] is None:
        return unavailable("There is no earlier period to compare with.")
    cur, prev = engine.between(df, p["start"], p["end"]), engine.between(df, p["prev_start"], p["prev_end"])
    if cur.empty or prev.empty:
        return unavailable(f"One of the two periods has no data ({_span(p)} vs {engine.iso(p['prev_start'])} to {engine.iso(p['prev_end'])}).")
    mc, mp = engine.measures(cur), engine.measures(prev)
    rows = []
    for key, label in (("revenue", "Revenue"), ("orders", "Orders"), ("aov", "Average order value"), ("profit", "Profit"), ("customers", "Customers")):
        if mc.get(key) is not None and mp.get(key) is not None:
            rows.append([label, round(float(mc[key]), 2), round(float(mp[key]), 2), engine.pct_change(mc[key], mp[key])])
    change = engine.pct_change(mc["revenue"], mp["revenue"])
    text = f"{p['label']} ({_span(p)}) versus the previous period ({engine.iso(p['prev_start'])} to {engine.iso(p['prev_end'])}): revenue {_fmt(mc['revenue'])} against {_fmt(mp['revenue'])}"
    text += f", {'up' if change >= 0 else 'down'} {abs(change):.1f}%." if change is not None else "."
    return {"status": "answered", "answer": text, "period": engine.period_json(p), "table": {"columns": ["Measure", "This period", "Previous period", "Change %"], "rows": rows}, "chart": {"type": "bar", "labels": ["Previous period", "This period"], "values": [round(mp["revenue"], 2), round(mc["revenue"], 2)], "label": "Revenue"}}


def explain_change(df, params):
    p = _period(df, params["period"])
    cur, prev = engine.between(df, p["start"], p["end"]), engine.between(df, p["prev_start"], p["prev_end"])
    if cur.empty or prev.empty or prev["revenue"].sum() == 0:
        return unavailable("I need data in both this period and the one before it to explain a change.")
    mc, mp = engine.measures(cur), engine.measures(prev)
    change = engine.pct_change(mc["revenue"], mp["revenue"])
    direction = "fell" if change < 0 else "rose"
    text = f"Revenue {direction} {abs(change):.1f}% ({_fmt(mp['revenue'])} to {_fmt(mc['revenue'])}) for {p['label'].lower()} ({_span(p)})."
    rows, notes = [], []
    for role in ("product", "category", "region", "customer"):
        for d in ins.drivers(df, role, (p["start"], p["end"]), (p["prev_start"], p["prev_end"])):
            rows.append([role.capitalize(), d["name"], d["previous"], d["current"], d["change"]])
        top = next((r for r in rows if r[0] == role.capitalize()), None)
        if top:
            notes.append(f"{role} '{top[1]}' ({_fmt(top[4])})")
    if notes:
        text += " The biggest movers were " + ", ".join(notes) + ". These show where the numbers changed most; the data alone cannot prove why."
    if mc["orders"] != mp["orders"]:
        text += f" Orders went from {mp['orders']:,} to {mc['orders']:,}."
    return {"status": "answered", "answer": text, "period": engine.period_json(p), "table": {"columns": ["Dimension", "Name", "Previous", "Current", "Change"], "rows": rows}}


def declining_products(df, params):
    if "product" not in df:
        return unavailable("I can't look at products because no product column is mapped.")
    p = _period(df, params["period"])
    found = [i for i in ins.build_insights(df, p) if i["id"] == "declining_products"]
    if not found:
        return {"status": "answered", "answer": f"No product's revenue fell by 20% or more in {p['label'].lower()} ({_span(p)}) compared with the period before.", "period": engine.period_json(p)}
    rows = found[0]["supporting_data"]["products"]
    return {"status": "answered", "answer": f"{found[0]['title']}: {found[0]['description']}. ({_span(p)})", "period": engine.period_json(p), "table": {"columns": ["Product", "Previous", "Current", "Change %"], "rows": [[r["name"], r["previous"], r["current"], r["change_pct"]] for r in rows]}}


def trends(df, params):
    p = _period(df, params["period"])
    items = ins.build_insights(df, p)
    if not items:
        return {"status": "answered", "answer": f"I found nothing unusual in {p['label'].lower()} ({_span(p)}).", "period": engine.period_json(p)}
    text = f"Key findings for {p['label'].lower()} ({_span(p)}): " + " ".join(f"{i + 1}) {it['title']}." for i, it in enumerate(items[:5]))
    return {"status": "answered", "answer": text, "period": engine.period_json(p), "table": {"columns": ["Severity", "Insight", "Suggested action"], "rows": [[i["severity"], i["title"], i["suggested_action"]] for i in items]}}


def forecast_tool(df, params):
    try:
        f = fc.forecast(df, params["metric"], params["periods"])
    except engine.AnalyticsError as exc:
        return unavailable(f"I can't forecast {params['metric']}: {exc}")
    rows = [[x["period"], x["value"], x["lower"], x["upper"]] for x in f["forecast"]]
    err = f["metrics"]["mape_pct"]
    text = f"Forecast {f['metric']} for the next {len(rows)} {f['granularity']}s: " + ", ".join(f"{r[0]}: {_fmt(r[1])}" for r in rows) + f". Model: {f['model'].replace('_', ' ')}"
    text += f", average error on held-back history {err}%." if err is not None else "."
    return {"status": "answered", "answer": text, "table": {"columns": ["Period", "Forecast", "Lower", "Upper"], "rows": rows}, "chart": {"type": "line", "labels": f["history"]["labels"][-12:] + [r[0] for r in rows], "values": f["history"]["values"][-12:] + [None] * len(rows), "forecast": [None] * len(f["history"]["values"][-12:]) + [r[1] for r in rows], "label": f["metric"].capitalize()}}


def churn_tool(df, params):
    try:
        r = ml.churn(df, 60)
    except engine.AnalyticsError as exc:
        return unavailable(f"I can't predict churn: {exc}")
    m = r["metrics"]
    text = f"Using a {r['horizon_days']}-day window, {r['bands']['high']} customers have a high chance of not returning and {r['bands']['medium']} a medium chance. On customers the model had not seen, its AUC was {m['auc']} (0.5 is a coin flip), and the {m['top_decile_churn_rate_pct']}% of the riskiest tenth who left compares with {m['base_churn_rate_pct']}% overall."
    if r["warning"]:
        text += " Warning: " + r["warning"]
    return {"status": "answered", "answer": text, "table": {"columns": ["Customer", "Chance of leaving", "Days since last purchase", "Purchases", "Spend"], "rows": [[c["customer"], c["probability"], c["recency_days"], c["purchases"], c["spend"]] for c in r["customers"][:15]]}}


def segments_tool(df, params):
    try:
        r = ml.segments(df)
    except engine.AnalyticsError as exc:
        return unavailable(f"I can't build customer segments: {exc}")
    text = f"I grouped {r['customers']} customers into {r['k']} segments by how recently, how often and how much they buy: " + ", ".join(f"{s['name']} ({s['customers']} customers, {s['revenue_share_pct']}% of revenue)" for s in r["segments"]) + "."
    return {"status": "answered", "answer": text, "table": {"columns": ["Segment", "Customers", "Revenue share %", "Avg days since last purchase", "Avg purchases"], "rows": [[s["name"], s["customers"], s["revenue_share_pct"], s["avg_recency_days"], s["avg_purchases"]] for s in r["segments"]]}}


def help_tool(df, params):
    have = [r for r in ("product", "customer", "region", "category", "cost") if r in df]
    lines = ["I answer questions about your uploaded data, and every number comes from a calculation on your own rows. I can cover: totals and averages, best and worst products/regions/customers, comparing periods, why sales changed, forecasts, unusual days, customer groups and who may stop buying, and what to improve."]
    if have:
        lines.append("Columns I found: " + ", ".join(have) + ".")
    return {"status": "answered", "answer": " ".join(lines), "examples": EXAMPLES[:8]}


def anomalies_tool(df, params):
    try:
        r = anomaly.detect(df, params.get("metric", "revenue"))
    except engine.AnalyticsError as exc:
        return unavailable(f"I can't check for unusual days: {exc}")
    rows = [[a["date"], a["actual"], a["expected"], f"{a['change_pct']:+.0f}%" if a["change_pct"] is not None else "-", "much higher" if a["direction"] == "high" else "much lower"] for a in r["anomalies"]]
    if not rows:
        return {"status": "answered", "answer": f"No unusual days found across {r['days_checked']} days. Daily {r['metric']} stayed within its normal range for each weekday.", "table": {"columns": ["Date", "Actual", "Normal for that weekday", "Difference", "Direction"], "rows": []}}
    top = r["anomalies"][0]
    text = f"{len(rows)} unusual day(s) found in {r['days_checked']} days. The biggest: {top['date']} had {_fmt(top['actual'])} against a normal {_fmt(top['expected'])} for that weekday."
    return {"status": "answered", "answer": text, "table": {"columns": ["Date", "Actual", "Normal for that weekday", "Difference", "Direction"], "rows": rows}, "limitations_extra": r["limitations"]}


def best_period_tool(df, params):
    d = df.copy()
    d["_m"] = d["date"].dt.to_period("M").astype(str)
    months = d.groupby("_m")["revenue"].sum()
    if len(months) > 1 and months.index[-1] == d["_m"].max():
        months = months.iloc[:-1] if d[d["_m"] == months.index[-1]]["date"].dt.day.max() < 25 else months  # ignore a clearly partial last month
    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    daily = d.groupby(d["date"].dt.normalize())["revenue"].sum()
    wk = daily.groupby(daily.index.dayofweek).mean()
    if months.empty or wk.empty:
        return unavailable("There is not enough data to compare months or weekdays.")
    bm, wm = months.idxmax(), months.idxmin()
    bd, wd = names[int(wk.idxmax())], names[int(wk.idxmin())]
    text = f"Best month: {bm} ({_fmt(months.max())}). Weakest month: {wm} ({_fmt(months.min())}). On average {bd} is the strongest weekday ({_fmt(wk.max())} per day) and {wd} the weakest ({_fmt(wk.min())})."
    return {"status": "answered", "answer": text, "table": {"columns": ["Weekday", "Average daily revenue"], "rows": [[names[int(i)], round(float(v), 2)] for i, v in wk.items()]}, "chart": {"type": "bar", "labels": [names[int(i)][:3] for i in wk.index], "values": [round(float(v), 2) for v in wk.values], "label": "Average daily revenue"}}


def overview_tool(df, params):
    p = _period(df, params["period"])
    cur, prev = engine.between(df, p["start"], p["end"]), engine.between(df, p["prev_start"], p["prev_end"])
    if cur.empty:
        return unavailable(f"There is no data for {p['label'].lower()} ({_span(p)}).")
    mc, mp = engine.measures(cur), engine.measures(prev)
    parts = []
    ch = engine.pct_change(mc["revenue"], mp.get("revenue")) if len(prev) else None
    parts.append(f"Revenue was {_fmt(mc['revenue'])}" + (f", {'up' if ch >= 0 else 'down'} {abs(ch):.1f}% on the previous period" if ch is not None else "") + ".")
    if mc.get("profit") is not None and mc["revenue"]:
        parts.append(f"Profit was {_fmt(mc['profit'])} ({mc['profit'] / mc['revenue'] * 100:.1f}% margin).")
    if "product" in cur:
        top = cur.groupby("product")["revenue"].sum().sort_values(ascending=False)
        parts.append(f"Best product: {top.index[0]} ({top.iloc[0] / top.sum() * 100:.0f}% of sales).")
    if "region" in cur:
        top = cur.groupby("region")["revenue"].sum().sort_values(ascending=False)
        parts.append(f"Best region: {top.index[0]}.")
    items = ins.build_insights(df, p)
    flagged = [i for i in items if i["severity"] in ("critical", "warning")]
    parts.append(f"{len(flagged)} thing(s) need attention." if flagged else "Nothing needs urgent attention.")
    rows = [["Revenue", round(float(mc["revenue"]), 2)]]
    for k, label in (("profit", "Profit"), ("orders", "Orders"), ("customers", "Customers")):
        if mc.get(k) is not None:
            rows.append([label, round(float(mc[k]), 2)])
    return {"status": "answered", "answer": f"{p['label']} ({_span(p)}): " + " ".join(parts), "period": engine.period_json(p), "insights": flagged, "table": {"columns": ["Measure", "Value"], "rows": rows}}
