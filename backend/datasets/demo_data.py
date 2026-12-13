"""Synthetic sales data for the clearly labelled demo workspace and for local testing."""
import numpy as np
import pandas as pd

PRODUCTS = [
    ("Basmati Rice 5kg", "Grocery", 480, 0.74, 10),
    ("Atta 10kg", "Grocery", 420, 0.78, 9),
    ("Cooking Oil 1L", "Grocery", 165, 0.82, 8),
    ("Toor Dal 1kg", "Grocery", 150, 0.80, 7),
    ("Milk 1L", "Dairy", 68, 0.85, 14),
    ("Paneer 200g", "Dairy", 95, 0.72, 5),
    ("Tea 500g", "Beverages", 260, 0.70, 6),
    ("Cold Drink 2L", "Beverages", 95, 0.68, 8),
    ("Biscuits", "Snacks", 30, 0.65, 12),
    ("Soap", "Personal Care", 45, 0.70, 6),
]
REGIONS = [("North", 0.28), ("South", 0.34), ("East", 0.16), ("West", 0.22)]


def generate_sales(start="2025-01-01", end="2026-11-30", seed=11, messy=True):
    rng = np.random.default_rng(seed)
    days = pd.date_range(start, end, freq="D")
    weights = np.array([p[4] for p in PRODUCTS], float)
    rows, order_no = [], 1000
    n_days = len(days)
    # Customers with their own habits: half exist from the start, the rest join later, and about a third stop buying for good.
    n_cust = 400
    first = np.where(rng.random(n_cust) < 0.5, 0, rng.integers(0, int(n_days * 0.8), n_cust))
    last = np.where(rng.random(n_cust) < 0.35, first + rng.integers(120, 500, n_cust), n_days + 1)
    habit = rng.lognormal(0, 0.6, n_cust)
    for i, day in enumerate(days):
        season = 1 + 0.18 * np.sin((day.month - 3) / 12 * 2 * np.pi) + (0.25 if day.month in (10, 11) else 0)
        trend = 1 + 0.9 * i / n_days
        weekend = 1.3 if day.weekday() >= 5 else 1.0
        orders = rng.poisson(9 * season * trend * weekend)
        active = np.where((first <= i) & (last >= i))[0]
        if len(active) == 0:
            active = np.arange(n_cust)
        w_c = habit[active] / habit[active].sum()
        for _ in range(orders):
            order_no += 1
            w = weights.copy()
            w[3] *= max(0.15, 1 - 0.8 * i / n_days)  # one product that fades, to give the insight engine something real to find
            k = rng.choice(len(PRODUCTS), p=w / w.sum())
            name, cat, price, cost_ratio, _ = PRODUCTS[k]
            cust = int(rng.choice(active, p=w_c))
            qty = int(rng.integers(1, 5))
            region = REGIONS[rng.choice(len(REGIONS), p=[r[1] for r in REGIONS])][0]
            revenue = round(price * qty * rng.uniform(0.97, 1.03), 2)
            rows.append([f"ORD-{order_no}", day.strftime("%Y-%m-%d"), f"Customer {cust + 1:03d}", name, cat, region, qty, revenue, round(revenue * cost_ratio, 2)])
    df = pd.DataFrame(rows, columns=["Order ID", "Order Date", "Customer", "Product", "Category", "Region", "Quantity", "Revenue", "Cost"])
    if messy:  # a few realistic problems so the cleaning tools have something to show
        dup = df.sample(25, random_state=seed)
        df = pd.concat([df, dup], ignore_index=True)
        df.loc[df.sample(15, random_state=seed + 1).index, "Region"] = ""
        df.loc[df.sample(10, random_state=seed + 2).index, "Product"] = df["Product"] + " "
    return df
