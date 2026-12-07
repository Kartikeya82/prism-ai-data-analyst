"""Generate data/retail_sales.csv and data/demo_orders.csv. Seeded, so every run writes the same files."""

from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).parent.parent / "data" / "retail_sales.csv"
DEMO = OUT.with_name("demo_orders.csv")
DEMO_ROWS = 5_000
UNIQUE_ROWS = 49_500
DUPLICATE_ROWS = 500

# category -> (products, base unit price)
CATALOGUE = {
    "Electronics": (["Headphones", "Monitor", "Webcam"], 95.0),
    "Furniture": (["Desk", "Chair", "Bookshelf"], 85.0),
    "Clothing": (["Jacket", "Sneakers", "Backpack"], 60.0),
    "Office Supplies": (["Notebook Pack", "Pen Set", "Planner"], 45.0),
}
# region -> demand multiplier
REGIONS = {"North": 1.0, "South": 0.8, "East": 1.1, "West": 1.35}
SALES_REPS = ["Asha", "Ben", "Carlos", "Dina", "Eli", "Farah", "Gita", "Hiro"]
SEGMENTS = ["Consumer", "Corporate", "Home Office"]


def generate() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    n = UNIQUE_ROWS

    # Two years of orders, with more of them in October-December.
    days = pd.date_range("2024-01-01", "2025-12-31")
    weights = np.where(days.month >= 10, 1.6, 1.0)
    order_date = days[rng.choice(len(days), size=n, p=weights / weights.sum())]

    category = rng.choice(list(CATALOGUE), size=n)
    product = [CATALOGUE[c][0][i] for c, i in zip(category, rng.integers(0, 3, size=n))]
    region = rng.choice(list(REGIONS), size=n)

    demand = np.array([REGIONS[r] for r in region])
    units = np.maximum(1, rng.poisson(rng.uniform(2, 40, size=n) * demand))
    base_price = np.array([CATALOGUE[c][1] for c in category])
    price = np.round(base_price * rng.uniform(0.85, 1.15, size=n), 2)
    discount = rng.choice([0.0, 0.05, 0.10, 0.15, 0.20], size=n)
    revenue = np.round(units * price * (1 - discount), 2)

    df = pd.DataFrame(
        {
            "order_date": order_date.strftime("%Y-%m-%d"),
            "product_category": category,
            "product_name": product,
            "region": region,
            "sales_rep": rng.choice(SALES_REPS, size=n),
            "units_sold": units,
            "unit_price": price,
            "revenue": revenue,
            # Blanked after revenue is computed, as if the value was not recorded.
            "discount_pct": np.where(rng.random(n) < 0.08, np.nan, discount),
            "customer_segment": rng.choice(SEGMENTS, size=n),
            "returned": rng.random(n) < 0.07,
        }
    )
    duplicates = df.iloc[rng.choice(n, size=DUPLICATE_ROWS, replace=False)]
    df = pd.concat([df, duplicates]).iloc[rng.permutation(n + DUPLICATE_ROWS)]
    return df.sort_values("order_date", kind="stable")


def demo_orders() -> pd.DataFrame:
    """A smaller table for the recorded demo, with a pattern for a model to find: large orders with a
    big discount are mostly returned, other orders rarely. retail_sales.csv has no such pattern."""
    df = generate().sample(DEMO_ROWS, random_state=7).sort_values("order_date", kind="stable")
    likely = (df["discount_pct"] >= 0.15) & (df["units_sold"] >= 30)
    rng = np.random.default_rng(7)
    df["returned"] = rng.random(len(df)) < np.where(likely, 0.85, 0.04)
    return df


if __name__ == "__main__":
    generate().to_csv(OUT, index=False, lineterminator="\n")
    demo_orders().to_csv(DEMO, index=False, lineterminator="\n")
    print(f"wrote {OUT} and {DEMO}")
