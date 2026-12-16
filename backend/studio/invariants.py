"""Independent checks on a tile's numbers. A check that cannot apply returns None, not a pass.

Week 1 has two: a breakdown adds up to its total, and filtering never adds to a non-negative measure.
A tile whose checks all pass is "Query checked". Nothing here is "Verified": that needs a recount
on a separate path (Week 4).
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def _same(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


def breakdown_matches_total(rows: list, total: float, cut_off: bool = False) -> Check | None:
    """The bars add up to the total over the same rows, Unknown included."""
    if cut_off:  # the result was cut at the row limit, so the sum is not the whole breakdown
        return None
    added = sum(value for _, value in rows)
    ok = _same(added, total)
    return Check(
        "Breakdown adds up to the total",
        ok,
        f"The {len(rows)} groups add up to {added:,.2f}; the total is {total:,.2f}.",
    )


def filtered_within_unfiltered(filtered: float, unfiltered: float, lowest: float) -> Check | None:
    """With a filter on, a measure whose rows are never negative cannot go up."""
    if lowest < 0:  # refunds make a filtered sum able to exceed the unfiltered one
        return None
    ok = filtered <= unfiltered or _same(filtered, unfiltered)
    return Check(
        "Filtering does not add",
        ok,
        f"Filtered {filtered:,.2f}; unfiltered {unfiltered:,.2f}.",
    )


def level(checks: list[Check]) -> str:
    if any(not c.ok for c in checks):
        return "Check failed"
    return "Query checked" if checks else "Spec checked"
