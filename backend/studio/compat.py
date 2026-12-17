"""Whether a saved dashboard still fits the data it was built on.

Broken: a column the dashboard uses is gone or changed type. Changed: the columns differ in some way
the dashboard does not use. Compatible: the same columns and types.
"""

from backend.studio import pages
from backend.studio.spec import Spec


def _used(spec: Spec) -> set[str]:
    fields = (
        [m.field for m in spec.measures]
        + [d.field for d in spec.dimensions]
        + [t.field for t in spec.tiles]
    )
    fields += [f.field for f in pages.all_filters(spec)] + [p.field for p in spec.pages]
    fields += [level for h in spec.hierarchies for level in h.levels]
    return {f for f in fields if f}


def check(spec: Spec, columns: list[dict]) -> dict:
    """`columns` is the dataset's current schema: dicts with name and type."""
    then = {c.name: c.type for c in spec.dataset.columns}
    now = {c["name"]: c["type"] for c in columns}
    used = _used(spec)
    missing = sorted(used & (then.keys() - now.keys()))
    retyped = sorted(n for n in used & then.keys() & now.keys() if then[n] != now[n])
    added = sorted(now.keys() - then.keys())
    if missing or retyped:
        state = "Broken"
    elif then != now:
        state = "Changed"
    else:
        state = "Compatible"
    return {"state": state, "missing": missing, "added": added, "retyped": retyped}
