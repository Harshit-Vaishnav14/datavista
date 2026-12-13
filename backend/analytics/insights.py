"""Automated insights. Each one is a rule over real rows and carries the numbers that triggered it."""
import numpy as np
import pandas as pd

from .engine import between, iso, measures, pct_change


def drivers(df, role, cur_p, prev_p, n=3):
    """Groups that contributed most to the change in revenue between two periods (negative first when revenue fell)."""
    if role not in df:
        return []
    cur = between(df, cur_p[0], cur_p[1]).groupby(role)["revenue"].sum()
    prev = between(df, prev_p[0], prev_p[1]).groupby(role)["revenue"].sum()
    delta = cur.sub(prev, fill_value=0).sort_values()
    total_delta = float(delta.sum())
    picks = delta.head(n) if total_delta < 0 else delta.tail(n)[::-1]
    return [
        {"name": str(k), "change": round(float(v), 2), "current": round(float(cur.get(k, 0)), 2), "previous": round(float(prev.get(k, 0)), 2)}
        for k, v in picks.items()
        if v != 0
    ]


WHY = {
    "revenue_down": ("A sustained fall in revenue shrinks cash available for stock, salaries and growth.", ["Seasonality or a holiday effect", "Stock-outs or a pricing change", "Loss of a few large customers", "Missing or late data entry for the period"]),
    "revenue_up": ("Knowing what drove growth lets you repeat it deliberately.", ["A promotion or new product", "Seasonal demand", "One large order that will not repeat"]),
    "cost_ratio_up": ("Rising costs against flat revenue directly reduce profit margin.", ["Supplier price increases", "Discounting", "One-off expenses booked in the period"]),
    "product_concentration": ("Depending on one product exposes the business if its demand or supply changes.", ["A flagship product", "Narrow catalogue", "Other products are not promoted"]),
    "region_concentration": ("Depending on one region exposes the business to local problems.", ["Limited reach elsewhere", "Branch size differences"]),
    "declining_products": ("Falling products erode revenue and can signal availability or pricing problems.", ["Out of stock", "Price change", "Substitutes or competitors", "Lifecycle decline"]),
    "top_region": ("Differences between regions show where practices work or fail.", ["Market size differences", "Staffing or stock differences", "Local competition"]),
    "daily_anomaly": ("Outlier days can distort averages and hide data-entry errors.", ["Data-entry error", "Bulk or one-off order", "System outage or closure"]),
    "returning_customers": ("Repeat buyers are cheaper to serve than new ones; a low share suggests weak retention.", ["Weak follow-up", "Mostly one-time purchases by nature of the product", "New acquisition campaign this period"]),
}


def _confidence(rows):
    if rows >= 200:
        return "high"
    return "medium" if rows >= 50 else "low"


def _insight(id_, title, description, severity, anchor, data, action):
    return {"id": id_, "title": title, "description": description, "severity": severity, "detected_on": iso(anchor), "supporting_data": data, "suggested_action": action}


def build_insights(df, p):
    out = []
    anchor = p["anchor"]
    cur, prev = between(df, p["start"], p["end"]), between(df, p["prev_start"], p["prev_end"])
    if cur.empty:
        return out
    mc, mp = measures(cur), measures(prev)
    period = f"{iso(p['start'])} to {iso(p['end'])}"
    has_prev = len(prev) > 0 and mp["revenue"] > 0

    # 1. revenue movement
    if has_prev:
        change = pct_change(mc["revenue"], mp["revenue"])
        data = {"current_revenue": round(mc["revenue"], 2), "previous_revenue": round(mp["revenue"], 2), "change_pct": change, "period": period}
        if change <= -10:
            sev = "critical" if change <= -25 else "warning"
            ds = {role: drivers(df, role, (p["start"], p["end"]), (p["prev_start"], p["prev_end"])) for role in ("product", "region") if role in df}
            data["biggest_decreases"] = ds
            top = next((v[0] for v in ds.values() if v), None)
            blame = f" The largest drop came from {top['name']} ({top['change']:,.0f})." if top else ""
            out.append(_insight("revenue_down", f"Revenue fell {abs(change):.1f}% versus the previous period", f"Revenue was {mc['revenue']:,.0f} against {mp['revenue']:,.0f} before.{blame}", sev, anchor, data, "Review the groups with the biggest decreases and check stock, pricing, or lost customers."))
        elif change >= 10:
            out.append(_insight("revenue_up", f"Revenue grew {change:.1f}% versus the previous period", f"Revenue was {mc['revenue']:,.0f} against {mp['revenue']:,.0f} before.", "positive", anchor, data, "Find what drove the growth and repeat it."))

    # 2. cost ratio
    if "cost" in df and has_prev and mc["revenue"] and mp["revenue"] and mp["cost"] is not None:
        r_cur, r_prev = mc["cost"] / mc["revenue"] * 100, mp["cost"] / mp["revenue"] * 100
        if r_cur - r_prev >= 5:
            out.append(_insight("cost_ratio_up", "Expenses are taking a bigger share of revenue", f"Expenses were {r_cur:.1f}% of revenue, up from {r_prev:.1f}%.", "warning", anchor, {"current_pct": round(r_cur, 2), "previous_pct": round(r_prev, 2)}, "Look for new or rising cost lines and renegotiate or cut where possible."))

    # 3. concentration
    for role, noun in (("product", "product"), ("region", "region")):
        if role in df:
            share = cur.groupby(role)["revenue"].sum().sort_values(ascending=False)
            if len(share) >= 3 and share.sum() > 0 and share.iloc[0] / share.sum() > 0.4:
                pct = share.iloc[0] / share.sum() * 100
                out.append(_insight(f"{role}_concentration", f"{pct:.0f}% of revenue comes from one {noun}", f"'{share.index[0]}' generated {share.iloc[0]:,.0f} of {share.sum():,.0f}.", "warning", anchor, {"name": str(share.index[0]), "share_pct": round(pct, 2)}, f"Reduce dependence on a single {noun} by growing the next best ones."))

    # 4. declining products
    if "product" in df and has_prev:
        a = cur.groupby("product")["revenue"].sum()
        b = prev.groupby("product")["revenue"].sum()
        joined = pd.DataFrame({"cur": a, "prev": b}).fillna(0)
        joined = joined[joined["prev"] > 0]
        joined["drop"] = joined["prev"] - joined["cur"]
        joined["pct"] = (joined["cur"] - joined["prev"]) / joined["prev"] * 100
        bad = joined[joined["pct"] <= -20].sort_values("drop", ascending=False).head(3)
        if len(bad):
            rows = [{"name": str(k), "current": round(float(r["cur"]), 2), "previous": round(float(r["prev"]), 2), "change_pct": round(float(r["pct"]), 1)} for k, r in bad.iterrows()]
            out.append(_insight("declining_products", f"{len(bad)} product(s) are selling at least 20% less", ", ".join(f"{r['name']} ({r['change_pct']}%)" for r in rows), "warning", anchor, {"products": rows}, "Check availability, price changes, or competitor activity for these products."))

    # 5. strongest region
    if "region" in df:
        reg = cur.groupby("region")["revenue"].sum().sort_values(ascending=False)
        if len(reg) >= 2 and reg.sum() > 0:
            out.append(_insight("top_region", f"{reg.index[0]} is the strongest region", f"It produced {reg.iloc[0] / reg.sum() * 100:.0f}% of revenue; the weakest is {reg.index[-1]} at {reg.iloc[-1] / reg.sum() * 100:.0f}%.", "info", anchor, {"top": str(reg.index[0]), "weakest": str(reg.index[-1])}, "Share what works in the top region with the weakest one."))

    # 6. unusual days
    daily = cur.groupby("date")["revenue"].sum()
    if len(daily) >= 14 and daily.std() > 0:
        z = (daily - daily.mean()) / daily.std()
        odd = z[np.abs(z) > 3].sort_values(key=np.abs, ascending=False).head(3)
        if len(odd):
            rows = [{"date": iso(d), "revenue": round(float(daily[d]), 2), "z_score": round(float(v), 2)} for d, v in odd.items()]
            out.append(_insight("daily_anomaly", f"Unusual revenue on {len(odd)} day(s)", ", ".join(f"{r['date']} ({r['revenue']:,.0f})" for r in rows), "warning", anchor, {"days": rows, "typical_daily_revenue": round(float(daily.mean()), 2)}, "Check these days for data entry errors, one-off bulk orders, or outages."))

    # 7. customer retention
    if "customer" in df:
        before = set(df[df["date"] < p["start"]]["customer"].dropna())
        now = set(cur["customer"].dropna())
        if now and before:
            returning = len(now & before) / len(now) * 100
            out.append(_insight("returning_customers", f"{returning:.0f}% of customers this period had bought before", f"{len(now & before)} of {len(now)} active customers are returning.", "info" if returning >= 30 else "warning", anchor, {"returning_pct": round(returning, 1), "customers": len(now)}, "Use offers or reminders to bring first-time buyers back."))

    conf = _confidence(len(cur))
    for item in out:
        why, maybe = WHY.get(item["id"], ("", []))
        item["finding_type"] = "statistical"          # the numbers above are measured from your rows
        item["why_it_matters"] = why
        item["possible_explanations"] = maybe          # hypotheses only; the data alone cannot confirm them
        item["confidence"] = conf
        item["limitations"] = f"Based on {len(cur):,} rows in {period}. Explanations are possibilities to check, not proven causes."
    order = {"critical": 0, "warning": 1, "positive": 2, "info": 3}
    return sorted(out, key=lambda i: order[i["severity"]])
