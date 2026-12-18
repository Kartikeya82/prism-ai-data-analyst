"""Linked tables in a dashboard (Studio v2, Week 15): copying the accepted links into a spec, and what a run
needs to read them.

A link is decided once, in the store (relationships.py, store.py), for the two datasets. A dashboard carries its
own copy (`spec.tables` and `spec.relationships`), so that it keeps working the same when a decision is undone
later, and so that the data version each lookup was checked on travels with it. Only the lookup tables whose
columns the dashboard uses (a dimension, a filter or a page) are joined into a query or written into a Power BI
model; the others are available to pick from and cost nothing.
"""

import re
from pathlib import Path

from backend.data import registry
from backend.studio import relationships, store
from backend.studio.spec import ALIAS, Spec, used_tables


def alias_for(name: str, taken: set[str]) -> str:
    """A table name for a dataset: its file name in lower-case letters, digits and underscores, not 'data',
    different from the ones already taken (customers, customers_2, ...)."""
    stem = re.sub(r"[^a-z0-9]+", "_", Path(name).stem.lower()).strip("_")[:30]
    stem = stem if stem and stem[0].isalpha() else f"t_{stem}".strip("_")
    stem = "lookup" if stem == "data" else stem
    alias, n = stem, 2
    while alias in taken or not ALIAS.fullmatch(alias):
        alias, n = f"{stem}_{n}", n + 1
    return alias


def sync(spec: dict, dataset_id: str) -> tuple[dict, list[str]]:
    """The spec (a dict) with every accepted link from `dataset_id` that it does not carry yet copied in. A link
    whose datasets have changed since it was checked (stale) or are gone is not copied; its reason is returned.
    A dashboard keeps the links it already has, whatever happens to the decision in the store."""
    out = {
        **spec,
        "tables": [*spec.get("tables", [])],
        "relationships": [*spec.get("relationships", [])],
    }
    have = {
        (t["dataset_id"], r["main_column"], r["column"])
        for t in out["tables"]
        for r in out["relationships"]
        if r["table"] == t["alias"]
    }
    taken = {t["alias"] for t in out["tables"]}
    taken |= {  # a main column `x.y` would clash with the field `y` of a table called x
        c["name"].partition(".")[0] for c in spec["dataset"]["columns"] if "." in c["name"]
    }
    skipped = []
    for link in store.links(dataset_id):
        if link["status"] != "accepted" or link["main"]["dataset_id"] != dataset_id:
            continue
        seen = relationships.describe(link)
        label = f"{link['main']['column']} to {seen['lookup'].get('name', link['lookup']['dataset_id'])}"
        if seen["stale"]:
            skipped.append(
                f"The link {label} was checked on other data than Prism holds now; check it again."
            )
            continue
        if (link["lookup"]["dataset_id"], link["main"]["column"], link["lookup"]["column"]) in have:
            continue
        record = registry.get(link["lookup"]["dataset_id"])
        alias = alias_for(record["name"], taken)
        taken.add(alias)
        out["tables"].append(
            {
                "alias": alias,
                "dataset_id": record["id"],
                "version": registry.version_id(record),
                "columns": [
                    {"name": c["name"], "type": c["type"]} for c in record["schema"]["columns"]
                ],
            }
        )
        out["relationships"].append(
            {
                "main_column": link["main"]["column"],
                "table": alias,
                "column": link["lookup"]["column"],
            }
        )
    return out, skipped


def lookup_state(spec: Spec) -> dict | None:
    """For the compatibility check: each linked table's alias -> its dataset's current (columns, version), or
    None when the dataset is gone. None when the spec links nothing."""
    if not spec.tables:
        return None
    found = {}
    for table in spec.tables:
        record = registry.get(table.dataset_id)
        found[table.alias] = (
            None
            if record is None
            else (
                [{"name": c["name"], "type": c["type"]} for c in record["schema"]["columns"]],
                registry.version_id(record),
            )
        )
    return found


def source(spec: Spec, dataset_id: str) -> dict:
    """What an engine is given to read the dashboard: the main dataset and the linked tables it uses (alias ->
    dataset id), with the versions of those, which a cached result depends on."""
    used = used_tables(spec)
    found = {"dataset_id": dataset_id}
    if used:
        found["lookups"] = {t.alias: t.dataset_id for t in used}
        found["lookup_versions"] = {
            t.alias: registry.version_id(registry.get(t.dataset_id)) for t in used
        }
    return found


def with_joins(spec: Spec, record: dict | None) -> dict | None:
    """The main dataset's record with the linked tables it is joined to (alias, main column, key column, the
    lookup's record), for the recount, which joins them in pandas and not in SQL."""
    used = used_tables(spec)
    if record is None or not used:
        return record
    joins = []
    for table in used:
        link = next(r for r in spec.relationships if r.table == table.alias)
        joins.append((table.alias, link.main_column, link.column, registry.get(table.dataset_id)))
    return {**record, "joins": joins}
