"""Whether a saved dashboard still fits the data it was built on.

Broken: a column the dashboard uses is gone or changed type. Changed: the columns differ in some way
the dashboard does not use. Compatible: the same columns and types.

A dashboard with linked tables (Week 15) is checked table by table: each lookup table the dashboard
carries is held to the same rule, against its own current columns, and a lookup dataset that is gone
or has a new version is reported. The state is the worst of them.
"""

from backend.studio import pages
from backend.studio.spec import Spec, lookup_field

_WORST = {"Compatible": 0, "Changed": 1, "Broken": 2}


def _used(spec: Spec) -> set[str]:
    fields = (
        [m.field for m in spec.measures]
        + [d.field for d in spec.dimensions]
        + [t.field for t in spec.tiles]
    )
    fields += [f.field for f in pages.all_filters(spec)] + [p.field for p in spec.pages]
    fields += [level for h in spec.hierarchies for level in h.levels]
    return {f for f in fields if f}


def _compare(then: dict, now: dict, used: set[str]) -> dict:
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


def check(
    spec: Spec,
    columns: list[dict],
    lookups: dict[str, tuple[list[dict], str] | None] | None = None,
) -> dict:
    """`columns` is the dataset's current schema: dicts with name and type. `lookups` maps each linked
    table's alias to its dataset's current (columns, version), or None when that dataset is gone; a
    table not named there is not checked."""
    used = _used(spec)
    tables = []
    keys = set()  # the main columns that links join on, for the tables the dashboard uses
    for table in spec.tables:
        if lookups is None or table.alias not in lookups:
            continue
        here = {
            n.partition(".")[2] for n in used if (hit := lookup_field(spec, n)) and hit[0] is table
        }
        link = next((r for r in spec.relationships if r.table == table.alias), None)
        if here and link:  # a table that is used is joined on its key and the main column
            here.add(link.column)
            keys.add(link.main_column)
        found = lookups[table.alias]
        if found is None:  # the dataset behind the table is gone
            report = {
                "state": "Broken",
                "missing": sorted(f"{table.alias}.{n}" for n in here) or [table.alias],
                "added": [],
                "retyped": [],
                "version_changed": True,
            }
        else:
            now, version = found
            report = _compare(
                {c.name: c.type for c in table.columns}, {c["name"]: c["type"] for c in now}, here
            )
            for part in ("missing", "added", "retyped"):
                report[part] = [f"{table.alias}.{n}" for n in report[part]]
            report["version_changed"] = version != table.version
            if report["version_changed"] and report["state"] == "Compatible":
                report["state"] = "Changed"  # same columns, new rows: a key may repeat now
        tables.append({"alias": table.alias, **report})
    main = {n for n in used if not lookup_field(spec, n)} | keys
    out = _compare(
        {c.name: c.type for c in spec.dataset.columns},
        {c["name"]: c["type"] for c in columns},
        main,
    )
    for t in tables:
        for part in ("missing", "added", "retyped"):
            out[part] = sorted({*out[part], *t[part]})
    state = max([out["state"], *(t["state"] for t in tables)], key=_WORST.__getitem__)
    return {**out, "state": state, **({"tables": tables} if tables else {})}
