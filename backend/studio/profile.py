"""What Studio knows about a dataset's columns when it builds or edits a dashboard: each column's
type, how many different values a text column has and what they are (when there are few), the range
of a date or number column, and how many values are missing.

Two small queries on the engine the dashboard already uses; the result is kept for each data version.
"""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from backend.data import registry
from backend.engines import strategy
from backend.execution.sandbox import ExecutionError
from backend.studio.semantics import _name, _text

VALUES_KEPT = 60  # a text column with more different values than this is not listed in full
_CACHE: OrderedDict[tuple, dict] = OrderedDict()
CACHE_KEPT = 16


def _stats_sql(columns: list[dict]) -> str:
    parts = []
    for n, c in enumerate(columns):
        name = _name(c["name"])
        if c["type"] == "categorical":
            parts.append(
                f"COUNT(DISTINCT {name}) AS a{n}, COUNT(CASE WHEN {name} IS NULL THEN 1 END) AS b{n}"
            )
        elif c["type"] == "numeric":
            parts.append(f"MIN({name}) AS a{n}, MAX({name}) AS b{n}")
        elif c["type"] == "datetime":
            day = f"CAST({name} AS DATE)"
            parts.append(f"CAST(MIN({day}) AS STRING) AS a{n}, CAST(MAX({day}) AS STRING) AS b{n}")
        else:
            parts.append(f"0 AS a{n}, 0 AS b{n}")
    return f"SELECT {', '.join(parts)} FROM data"


def _values_sql(name: str) -> str:
    return (
        f"SELECT DISTINCT CAST({_name(name)} AS STRING) AS v FROM data "
        f"WHERE {_name(name)} IS NOT NULL ORDER BY v NULLS LAST LIMIT {VALUES_KEPT}"
    )


def build(dataset_id: str) -> dict:
    """{"columns": [{name, type, ...}], "row_count"}. A text column carries `distinct`, `missing` and
    `values` (all of them when there are at most VALUES_KEPT); a number or date column carries `min` and
    `max`. If the engine cannot be asked, only names and types are given."""
    record = registry.get(dataset_id)
    key = (dataset_id, registry.version_id(record))
    if key in _CACHE:
        return _CACHE[key]
    columns = [{"name": c["name"], "type": c["type"]} for c in record["schema"]["columns"]]
    profile = {"columns": columns, "row_count": record["schema"]["row_count"]}
    source = {"dataset_id": dataset_id}
    try:
        row = strategy.run("run_sql_query", {"query": _stats_sql(columns)}, source)[0]["rows"][0]
        for n, c in enumerate(columns):
            first, second = row[2 * n], row[2 * n + 1]
            if c["type"] == "categorical":
                c.update(distinct=first, missing=second)
            elif c["type"] in ("numeric", "datetime"):
                c.update(min=first, max=second)
        text = [
            c["name"]
            for c in columns
            if c["type"] == "categorical" and 0 < c["distinct"] <= VALUES_KEPT
        ]
        if text:
            # one small query per column, a few at a time: a UNION of them is not something Spark
            # is allowed to run (see backend/engines/sql_subset.py)
            with ThreadPoolExecutor(max_workers=4) as pool:
                found = list(
                    pool.map(
                        lambda n: strategy.run("run_sql_query", {"query": _values_sql(n)}, source),
                        text,
                    )
                )
            for name, (output, _) in zip(text, found):
                next(c for c in columns if c["name"] == name)["values"] = [
                    row[0] for row in output["rows"]
                ]
    except ExecutionError:
        pass
    _CACHE[key] = profile
    while len(_CACHE) > CACHE_KEPT:
        _CACHE.popitem(last=False)
    return profile


def with_tables(profile: dict, spec: dict) -> dict:
    """The dataset's profile with the text columns of the dashboard's linked tables added as `alias.column`,
    so that a request can name them (`sales by customer segment`). A linked column can show Unknown (a row with
    no match), so it is never reported as having no missing values."""
    columns = list(profile["columns"])
    for table in spec.get("tables", []):
        if registry.get(table["dataset_id"]) is None:
            continue
        keys = {r["column"] for r in spec.get("relationships", []) if r["table"] == table["alias"]}
        for c in build(table["dataset_id"])["columns"]:
            if c["type"] == "categorical" and c["name"] not in keys:  # a key repeats the main one
                columns.append(
                    {
                        **c,
                        "name": f"{table['alias']}.{c['name']}",
                        "missing": max(c.get("missing") or 0, 1),
                    }
                )
    return {**profile, "columns": columns}


def brief(profile: dict, samples: int = 8) -> list[dict]:
    """The field list given to the model: type, and a few example values or the range."""
    out = []
    for c in profile["columns"]:
        item = {"name": c["name"], "type": c["type"]}
        if c.get("values"):
            item["examples"] = c["values"][:samples]
        elif c["type"] in ("numeric", "datetime") and c.get("min") is not None:
            item["range"] = [c["min"], c["max"]]
        out.append(item)
    return out
