"""Loading a table to train on, without reading more of the file than the memory allows.

DuckDB counts the rows and the distinct values of the text columns in the file itself. The memory
estimate (memory.py) is compared with the share of free memory a run may use. If it fits, the file is
loaded as always. If not, DuckDB draws the rows: a random sample of 20,000, or for a target with
2 to 10 values a quota from each class (so a rare class is not lost), and only those rows reach
pandas. Columns of the sample are typed as the whole file was (the types stored when it was loaded).
"""

from pathlib import Path
from typing import Callable

import pandas as pd

from backend.analytics.ml import memory, problem_detector
from backend.analytics.ml.trainer import MAX_ROWS
from backend.data.schema import tidy, typed
from backend.engines import duckdb_engine


def load(
    source: dict,
    target: str,
    kinds: dict[str, str] | None,
    load_full: Callable[[dict], pd.DataFrame],
) -> tuple[pd.DataFrame, dict]:
    """The table to train on and what was done to get it: `loaded` is "full" or "sample"; also
    `estimate_mb`, `budget_mb`, `original_rows` and, for a sample of a class target, `original_classes`
    (rows of each class in the file). `kinds` is the stored type of each column (None: no estimate).
    """
    allowed = memory.budget()
    info = {"loaded": "full", "estimate_mb": None, "budget_mb": allowed / 2**20}
    if "path" not in source or not kinds or target not in kinds or kinds[target] == "datetime":
        return load_full(source), info
    path = Path(source["path"])
    text = [name for name, kind in kinds.items() if kind == "categorical" and name != target]
    found = duckdb_engine.shape(path, target, [*text, target], allowed)
    if found is None:
        return load_full(source), info
    distinct = found["distinct"]
    needed = memory.estimate(found["rows"], memory.width(kinds, distinct, target))
    info |= {"estimate_mb": needed / 2**20, "original_rows": found["rows"]}
    if needed <= allowed:
        return load_full(source), info
    if 2 <= distinct[target] <= problem_detector.MAX_CLASSES:
        counts = duckdb_engine.class_counts(path, target, allowed)
        drawn = duckdb_engine.sample_classes(path, target, memory.quotas(counts), allowed)
        info["original_classes"] = dict(
            zip(_names(counts, kinds[target]), (int(n) for n in counts.values()))
        )
    else:
        drawn = duckdb_engine.sample_rows(path, target, MAX_ROWS, allowed)
    return typed(tidy(drawn), kinds), {**info, "loaded": "sample"}


def recent(
    source: dict,
    args: dict,
    kinds: dict[str, str] | None,
    load_full: Callable[[dict], pd.DataFrame],
) -> tuple[pd.DataFrame, dict]:
    """The table for a time series. If the date and value columns of the file would not fit in the
    memory allowed, the most recent rows that fit (the earliest date among them is dropped, as a cut
    can leave it short). `loaded` is "full" or "recent"; the series code states the rest."""
    allowed = memory.budget()
    info = {"loaded": "full", "estimate_mb": None, "budget_mb": allowed / 2**20}
    date_col, value_col = args.get("date_col"), args.get("value_col")
    if date_col is None and kinds:
        dates = [name for name, kind in kinds.items() if kind == "datetime"]
        date_col = dates[0] if len(dates) == 1 else None
    if "path" not in source or not kinds or not date_col or kinds.get(value_col) != "numeric":
        return load_full(source), info
    if kinds.get(date_col) != "datetime":
        return load_full(source), info
    path = Path(source["path"])
    found = duckdb_engine.shape(path, date_col, [], allowed)
    if found is None:
        return load_full(source), info
    needed = memory.estimate(found["rows"], 2)
    info |= {"estimate_mb": needed / 2**20, "original_rows": found["rows"]}
    if needed <= allowed:
        return load_full(source), info
    keep = max(allowed // (2 * memory.BYTES * memory.COPIES), 1)
    drawn = duckdb_engine.recent_rows(path, date_col, [date_col, value_col], keep, allowed)
    if drawn is None:
        return load_full(source), info
    frame = typed(tidy(drawn), kinds)
    frame = frame[frame[date_col] != frame[date_col].min()]
    return frame, {**info, "loaded": "recent", "rows_read": len(frame)}


def _names(values, kind: str) -> list[str]:
    """Class values as the model tools name them: the column typed, then written out."""
    column = typed(pd.DataFrame({"v": pd.Series(list(values), dtype=object)}), {"v": kind})["v"]
    return [str(value) for value in column]
