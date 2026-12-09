"""Writes a large Parquet file of made-up orders, for trying Spark on data bigger than memory.

    python scripts/make_big_parquet.py D:/big/orders.parquet --rows 3500000000

About 230 million rows make 1 GB (15 GB is about 3.5 billion rows). Chunks are made by several
processes and written in order,
so this needs little memory itself.
Then register it where it is:  POST /datasets/register  {"path": "D:/big/orders.parquet"}
"""

import argparse
import os
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

REGIONS = np.array(["north", "south", "east", "west", "central"])
CHUNK = 2_000_000


def chunk(start: int, n: int, seed: int) -> pa.Table:
    rng = np.random.default_rng(
        [seed, start]
    )  # each chunk has its own stream, so any worker can make it
    amount = rng.normal(500, 200, n).round(2)
    missing = rng.random(n) < 0.02  # real nulls, not NaN: engines treat NaN differently
    return pa.table(
        {
            "id": np.arange(start, start + n),
            "region": REGIONS[rng.integers(0, len(REGIONS), n)],
            "qty": rng.integers(1, 10, n),
            "amount": pa.array(amount, mask=missing),
        }
    )


def write(path: Path, rows: int, seed: int = 7, workers: int | None = None) -> None:
    """Chunks are made by several processes at once and written in order by this one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    starts = range(0, rows, CHUNK)
    jobs = [(a, min(CHUNK, rows - a), seed) for a in starts]
    writer = None
    count = workers or max(1, (os.cpu_count() or 2) - 1)
    try:
        with ProcessPoolExecutor(count) as pool:
            pending = deque()  # a bounded window: only a few chunks wait for the writer
            queue = deque(jobs)
            while queue or pending:
                while queue and len(pending) < count * 2:
                    pending.append(pool.submit(chunk, *queue.popleft()))
                table = pending.popleft().result()
                writer = writer or pq.ParquetWriter(
                    path, table.schema, compression="zstd", compression_level=1
                )
                writer.write_table(table)
    finally:
        if writer:
            writer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--rows", type=int, required=True)
    arguments = parser.parse_args()
    began = time.time()
    write(arguments.path, arguments.rows)
    size = arguments.path.stat().st_size / 2**20
    print(f"{arguments.path}: {size:,.0f} MB in {time.time() - began:,.0f} s")
