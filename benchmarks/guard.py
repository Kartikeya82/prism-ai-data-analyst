"""Fails if an operation has become much slower than the recorded baseline.

    python -m benchmarks.guard                # the 10 MB file, DuckDB and pandas (under a minute)
    python -m benchmarks.guard --sizes small medium

Run by hand on the machine the baseline was taken on: timings from another machine (CI's, say) are
not comparable, so this is not part of CI.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "benchmarks" / "baseline.json"
MARGIN = 1.5  # times the baseline
NOISE = 0.3  # seconds: a difference smaller than this is not a slowdown


def slower(baseline: list[dict], now: list[dict]) -> list[str]:
    """One line per operation that is past the margin, or that used to work and now does not."""

    def key(row: dict) -> tuple:
        return row.get("size"), row["operation"], row.get("asked")

    before = {key(r): r for r in baseline if r.get("median_seconds") is not None}
    found = []
    for row in now:
        then = before.get(key(row))
        if then is None:
            continue
        was, new = then["median_seconds"], row.get("median_seconds")
        name = " ".join(map(str, key(row)))
        if new is None:
            found.append(f"{name}: took {was} s, now fails ({row.get('error')})")
        elif new > was * MARGIN and new - was > NOISE:
            found.append(f"{name}: took {was} s, now {new} s")
    return found


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", nargs="+", default=["small"])
    parser.add_argument("--engines", nargs="+", default=["duckdb", "pandas"])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "now.json"
        subprocess.run(
            [sys.executable, "-m", "benchmarks.run", "--sizes", *args.sizes]
            + ["--engines", *args.engines, "--out", str(out)],
            check=True,
            cwd=ROOT,
        )
        now = json.loads(out.read_text())["results"]
    found = slower(json.loads(BASELINE.read_text())["results"], now)
    if found:
        print("Slower than the baseline:", *found, sep="\n  ")
        sys.exit(1)
    print("No operation is more than 1.5 times slower than the baseline.")


if __name__ == "__main__":
    main()
