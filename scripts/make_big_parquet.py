"""Writes a large Parquet file of made-up orders, for trying Spark on data bigger than memory.

    python scripts/make_big_parquet.py D:/big/orders.parquet --rows 600000000

About 40 million rows make 1 GB. Rows are written in chunks, so this needs little memory itself.
Then register it where it is:  POST /datasets/register  {"path": "D:/big/orders.parquet"}
"""

import argparse
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

REGIONS = np.array(["north", "south", "east", "west", "central"])
CHUNK = 2_000_000


def write(path: Path, rows: int, seed: int = 7) -> None:
    rng = np.random.default_rng(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = None
    done = 0
    try:
        while done < rows:
            n = min(CHUNK, rows - done)
            amount = rng.normal(500, 200, n).round(2)
            missing = rng.random(n) < 0.02  # real nulls, not NaN: engines treat NaN differently
            table = pa.table(
                {
                    "id": np.arange(done, done + n),
                    "region": REGIONS[rng.integers(0, len(REGIONS), n)],
                    "qty": rng.integers(1, 10, n),
                    "amount": pa.array(amount, mask=missing),
                }
            )
            writer = writer or pq.ParquetWriter(path, table.schema, compression="zstd")
            writer.write_table(table)
            done += n
    finally:
        if writer:
            writer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--rows", type=int, required=True)
    arguments = parser.parse_args()
    write(arguments.path, arguments.rows)
    print(f"{arguments.path}: {arguments.path.stat().st_size / 2**20:,.0f} MB")
