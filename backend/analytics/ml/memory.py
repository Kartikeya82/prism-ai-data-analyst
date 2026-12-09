"""How much memory a training run needs, and what share of the free memory it may use.

The estimate is rows x predictor columns x 8 bytes x COPIES. COPIES = 6 covers the raw table, the
numeric design matrix, the train and test copies of it, and the estimator's own working memory (a
forest or a boosted model holds roughly the data again while it fits). It is an estimate, not a
measurement, and is shown as one.
"""

import os
import sys

import psutil

from backend.analytics.ml.features import ONE_HOT_MAX
from backend.analytics.ml.trainer import MAX_ROWS, MIN_PER_CLASS
from backend.execution import sandbox

COPIES = 6
BYTES = 8
DEFAULT_SHARE = 0.5


def share() -> float:
    """The share of free memory a training run may use: PRISM_ML_MEMORY_SHARE, 0.5 if unset."""
    try:
        value = float(os.environ.get("PRISM_ML_MEMORY_SHARE", DEFAULT_SHARE))
    except ValueError:
        return DEFAULT_SHARE
    return value if value > 0 else DEFAULT_SHARE


def budget() -> int:
    """Bytes a run may use. Where the sandbox limits memory (not on Windows), that limit is the
    ceiling, as free memory above it cannot be used."""
    free = psutil.virtual_memory().available
    if sys.platform != "win32":
        free = min(free, sandbox.MEMORY_BYTES)
    return int(share() * free)


def width(kinds: dict[str, str], distinct: dict[str, int], target: str) -> int:
    """Predictor columns after encoding, plus the target: numbers and yes/no count one each, a text
    column with at most ONE_HOT_MAX values one less than its values (the first is dropped), dates
    and longer text none (they are left out of a model)."""
    total = 1
    for name, kind in kinds.items():
        if name == target:
            continue
        if kind in ("numeric", "boolean"):
            total += 1
        elif kind == "categorical" and distinct.get(name, 0) <= ONE_HOT_MAX:
            total += max(distinct.get(name, 1) - 1, 1)
    return total


def estimate(rows: int, columns: int) -> int:
    return rows * columns * BYTES * COPIES


def quotas(counts: dict[str, int], total: int = MAX_ROWS) -> dict[str, int]:
    """Rows to draw from each class: every class keeps at least MIN_PER_CLASS rows (or all it has),
    and the rest of `total` is shared in proportion to what the class has beyond that."""
    base = {name: min(n, MIN_PER_CLASS) for name, n in counts.items()}
    spare = max(total - sum(base.values()), 0)
    room = {name: counts[name] - base[name] for name in counts}
    pool = sum(room.values())
    if pool <= spare:
        return dict(counts)
    shares = {name: spare * room[name] / pool for name in counts}
    given = {name: base[name] + int(shares[name]) for name in counts}
    left = total - sum(given.values())
    for name in sorted(counts, key=lambda n: (-(shares[n] - int(shares[n])), n))[: max(left, 0)]:
        given[name] += 1
    return given
