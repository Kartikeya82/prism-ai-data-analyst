"""Pointing a dashboard at the columns the data has now: renamed fields, and a refreshed snapshot of
the schema so the dashboard is no longer "Changed"."""

import copy


def apply(
    spec: dict,
    mapping: dict[str, str],
    columns: list[dict],
    version: str,
    tables: dict | None = None,
) -> dict:
    """The spec with every use of an old column name replaced, and the dataset snapshot renewed. The
    result is checked by the caller with the same rules as any saved spec."""
    out = copy.deepcopy(spec)

    def renamed(name):
        return mapping.get(name, name)

    for part in (*out.get("measures", []), *out.get("dimensions", []), *out.get("filters", [])):
        if part.get("field"):
            part["field"] = renamed(part["field"])
    for page in out.get("pages", []):
        if page.get("field"):
            page["field"] = renamed(page["field"])
        for f in page.get("filters", []):
            f["field"] = renamed(f["field"])
    for h in out.get("hierarchies", []):
        h["levels"] = [renamed(level) for level in h["levels"]]
    for tile in out.get("tiles", []):
        if tile.get("date"):
            tile["date"] = renamed(tile["date"])
        if tile.get("field"):  # a histogram's column
            tile["field"] = renamed(tile["field"])
    if out.get("main_date"):
        out["main_date"] = renamed(out["main_date"])
    for link in out.get(
        "relationships", []
    ):  # the main column a link joins on may have been renamed
        link["main_column"] = renamed(link["main_column"])
        link["column"] = renamed(f"{link['table']}.{link['column']}").partition(".")[2]
    for table in out.get("tables", []):  # a linked table: its columns and version as they are now
        if tables and table["alias"] in tables:
            now, there = tables[table["alias"]]
            table["version"] = there
            table["columns"] = [{"name": c["name"], "type": c["type"]} for c in now]
    out["dataset"] = {
        **out["dataset"],
        "version": version,
        "columns": [{"name": c["name"], "type": c["type"]} for c in columns],
    }
    return out
