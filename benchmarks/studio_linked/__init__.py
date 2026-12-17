"""The Prism Studio linked-tables benchmark (Studio plan, Weeks 14-15): sales, customers and products.
Everything is made from a fixed seed, and the faults are put in by construction so that they can be
checked by hand (see COUNTS) and by pandas (see expected.py).

    sales      6,000 rows. customer_id is text (C0001), product_id is a whole number.
    customers  501 rows for 500 customers: the id C0007 is on two rows (a conflicting record, as in a
               real export). A link to this table must be refused.
    customers_unique  the same table with the second C0007 row dropped. A link to it holds.
    products   60 rows, product_id 1 to 60.

Orphan keys: 150 sales rows name a customer who is not in the table (20 different ids, C9001 to C9020),
40 sales rows have no customer id, and 90 sales rows name a product that is not in the table (5
different ids, 901 to 905).

    python -m benchmarks.studio_linked     # rewrites the four Parquet files beside this one
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 2026
SALES, CUSTOMERS, PRODUCTS = 6_000, 500, 60
DUPLICATE_ID = "C0007"
COUNTS = {
    "sales_rows": SALES,
    "customer_orphan_rows": 150,
    "customer_orphan_ids": 20,
    "customer_missing_key_rows": 40,
    "product_orphan_rows": 90,
    "product_orphan_ids": 5,
    "customer_rows": CUSTOMERS + 1,
    "duplicate_customer_id": DUPLICATE_ID,
}
SEGMENTS = ["Consumer", "Corporate", "Small Business"]
COUNTRIES = ["Germany", "France", "Spain", "Italy"]
CATEGORIES = ["Books", "Games", "Home", "Garden", "Sport"]


def customers_unique() -> pd.DataFrame:
    rng = np.random.default_rng(SEED + 10)
    return pd.DataFrame(
        {
            "customer_id": [f"C{n:04d}" for n in range(1, CUSTOMERS + 1)],
            "customer_name": [f"Customer {n}" for n in range(1, CUSTOMERS + 1)],
            "segment": rng.choice(SEGMENTS, CUSTOMERS),
            "country": rng.choice(COUNTRIES, CUSTOMERS),
        }
    )


def customers() -> pd.DataFrame:
    frame = customers_unique()
    twin = frame[frame["customer_id"] == DUPLICATE_ID].copy()
    twin["segment"] = [s for s in SEGMENTS if s != twin["segment"].iloc[0]][
        0
    ]  # a conflicting record
    return pd.concat([frame, twin], ignore_index=True)


def products() -> pd.DataFrame:
    rng = np.random.default_rng(SEED + 20)
    return pd.DataFrame(
        {
            "product_id": np.arange(1, PRODUCTS + 1),
            "product_name": [f"Product {n}" for n in range(1, PRODUCTS + 1)],
            "category": rng.choice(CATEGORIES, PRODUCTS),
            "unit_cost": np.round(rng.uniform(2, 40, PRODUCTS), 2),
        }
    )


def sales() -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    frame = pd.DataFrame(
        {
            "sale_id": np.arange(1, SALES + 1),
            "sale_date": pd.Timestamp("2025-01-01")
            + pd.to_timedelta(rng.integers(0, 365, SALES), unit="D"),
            "customer_id": [f"C{n:04d}" for n in rng.integers(1, CUSTOMERS + 1, SALES)],
            "product_id": pd.array(rng.integers(1, PRODUCTS + 1, SALES), dtype="Int64"),
            "amount": np.round(rng.lognormal(4.0, 0.6, SALES), 2),
            "quantity": rng.integers(1, 9, SALES),
        }
    )
    # Faults go on rows chosen without overlap, so each count is exact.
    rows = rng.permutation(SALES)
    wrong_customer, no_customer, wrong_product = rows[:150], rows[150:190], rows[190:280]
    frame.loc[wrong_customer, "customer_id"] = [f"C{9001 + n}" for n in rng.integers(0, 20, 150)]
    frame.loc[wrong_customer[:20], "customer_id"] = [
        f"C{9001 + n}" for n in range(20)
    ]  # all 20 appear
    frame.loc[no_customer, "customer_id"] = None
    frame.loc[wrong_product, "product_id"] = rng.integers(901, 906, 90)
    frame.loc[wrong_product[:5], "product_id"] = list(range(901, 906))  # all 5 appear
    return frame


def make(directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    frames = {
        "sales": sales(),
        "customers": customers(),
        "customers_unique": customers_unique(),
        "products": products(),
    }
    paths = {name: directory / f"{name}.parquet" for name in frames}
    for name, frame in frames.items():
        frame.to_parquet(paths[name], index=False)
    return paths


if __name__ == "__main__":
    for name, path in make(Path(__file__).parent).items():
        print(path, path.stat().st_size // 1024, "KB")
