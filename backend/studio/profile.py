"""What Studio knows about a dataset's columns when it builds or edits a dashboard: each column's
type, how many different values a text column has and what they are (when there are few), the range
of a date or number column, and how many values are missing.

Two small queries on the engine the dashboard already uses; the result is kept for each data version.
"""

from collections import OrderedDict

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
                f"COUNT(DISTINCT {name}) AS a{n}, COUNT(*) FILTER (WHERE {name} IS NULL) AS b{n}"
            )
        elif c["type"] == "numeric":
            parts.append(f"MIN({name}) AS a{n}, MAX({name}) AS b{n}")
        elif c["type"] == "datetime":
            day = f"CAST({name} AS DATE)"
            parts.append(
                f"strftime(MIN({day}), '%Y-%m-%d') AS a{n}, strftime(MAX({day}), '%Y-%m-%d') AS b{n}"
            )
        else:
            parts.append(f"0 AS a{n}, 0 AS b{n}")
    return f"SELECT {', '.join(parts)} FROM data"


def _values_sql(names: list[str]) -> str:
    return " UNION ALL ".join(
        f"SELECT {_text(n)} AS col, v FROM (SELECT DISTINCT CAST({_name(n)} AS VARCHAR) AS v "
        f"FROM data WHERE {_name(n)} IS NOT NULL ORDER BY 1 LIMIT {VALUES_KEPT})"
        for n in names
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
            found = strategy.run("run_sql_query", {"query": _values_sql(text)}, source)[0]["rows"]
            for c in columns:
                if c["name"] in text:
                    c["values"] = [v for col, v in found if col == c["name"]]
    except ExecutionError:
        pass
    _CACHE[key] = profile
    while len(_CACHE) > CACHE_KEPT:
        _CACHE.popitem(last=False)
    return profile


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
