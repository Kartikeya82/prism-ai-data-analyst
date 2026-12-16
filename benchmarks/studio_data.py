"""The two Prism Studio benchmark datasets (Studio plan, Week 1). Both are made from a fixed seed.

`clean`: 20,000 orders, four regions, 40 products, one currency, no gaps.
`hard`: 31,000 rows with what real exports have: nulls, exact duplicate rows, three date columns,
refunds (negative amounts), two currencies, 5,200 products, and null or misspelled regions.

    python -m benchmarks.studio_data      # rewrites benchmarks/studio_clean.parquet and studio_hard.parquet
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 2026
REGIONS = ["North", "South", "East", "West"]
MISSPELT = ["north", "Nrth", " West", "Wst", "Estt", "SOUTH"]


def _orders(rng: np.random.Generator, rows: int, products: int) -> pd.DataFrame:
    ordered = pd.Timestamp("2025-01-01") + pd.to_timedelta(rng.integers(0, 546, rows), unit="D")
    shipped = ordered + pd.to_timedelta(rng.integers(1, 6, rows), unit="D")
    delivered = shipped + pd.to_timedelta(rng.integers(1, 7, rows), unit="D")
    return pd.DataFrame(
        {
            "order_id": np.arange(1, rows + 1),
            "order_date": ordered,
            "shipment_date": shipped,
            "delivery_date": delivered,
            "region": rng.choice(REGIONS, rows),
            "product": [f"P{n:04d}" for n in rng.integers(0, products, rows)],
            "currency": "USD",
            "amount": np.round(rng.lognormal(4.0, 0.6, rows), 2),
            "quantity": rng.integers(1, 9, rows),
            "status": rng.choice(["completed", "cancelled"], rows, p=[0.92, 0.08]),
        }
    )


def clean() -> pd.DataFrame:
    return _orders(np.random.default_rng(SEED), 20_000, 40)


def hard() -> pd.DataFrame:
    rng = np.random.default_rng(SEED + 1)
    frame = _orders(rng, 30_000, 5_200)
    rows = len(frame)
    frame.loc[rng.random(rows) < 0.35, "currency"] = "EUR"
    frame.loc[rng.random(rows) < 0.06, "amount"] *= -1  # refunds
    spelling = rng.random(rows) < 0.05
    frame.loc[spelling, "region"] = rng.choice(MISSPELT, spelling.sum())
    frame.loc[rng.random(rows) < 0.04, "region"] = None
    frame.loc[rng.random(rows) < 0.02, "amount"] = None
    frame.loc[rng.random(rows) < 0.01, "status"] = None
    for column in ("order_date", "shipment_date", "delivery_date"):
        frame.loc[rng.random(rows) < 0.03, column] = pd.NaT
    # A time of day on the order date, so that a date filter must compare days, not instants.
    frame["order_date"] = frame["order_date"] + pd.to_timedelta(
        rng.integers(0, 86_400, rows), unit="s"
    )
    duplicates = frame.sample(1_000, random_state=SEED)
    return pd.concat([frame, duplicates], ignore_index=True)


def make(directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    paths = directory / "studio_clean.parquet", directory / "studio_hard.parquet"
    clean().to_parquet(paths[0], index=False)
    hard().to_parquet(paths[1], index=False)
    return paths


if __name__ == "__main__":
    for path in make(Path(__file__).parent):
        print(path, path.stat().st_size // 1024, "KB")
