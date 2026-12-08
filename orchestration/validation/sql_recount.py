"""Recomputes simple SUM, AVG and COUNT queries with pandas and compares. Any other shape gives
None, "not recounted": a wrong warning would be worse than none. This checks the figures, not
whether the query asks the right thing."""

import json
import math
import operator

import duckdb
import pandas as pd

COMPARE = {
    "COMPARE_EQUAL": operator.eq,
    "COMPARE_NOTEQUAL": operator.ne,
    "COMPARE_LESSTHAN": operator.lt,
    "COMPARE_GREATERTHAN": operator.gt,
    "COMPARE_LESSTHANOREQUALTO": operator.le,
    "COMPARE_GREATERTHANOREQUALTO": operator.ge,
}


class _NotSimple(Exception):
    pass


def parse(query: str) -> dict | None:
    """DuckDB's own reading of one SELECT, or None."""
    with duckdb.connect() as connection:
        (text,) = connection.execute("SELECT json_serialize_sql(?::VARCHAR)", [query]).fetchone()
    tree = json.loads(text)
    if tree.get("error") or len(tree.get("statements", [])) != 1:
        return None
    return tree["statements"][0]["node"]


def recount(query: str, frame: pd.DataFrame, output: pd.DataFrame) -> dict | None:
    """The verdict on `output`, the result of `query` on `frame`, or None if not recounted."""
    node = parse(query)
    if node is None:
        return None
    try:
        return _verdict(_checks(node, frame, output))
    except (_NotSimple, KeyError, TypeError, ValueError):
        return None


def _verdict(checks: list[tuple]) -> dict:
    """The shape of `ValidationResult`. Not the verifier's own helper: that module loads scipy,
    and every query process would pay for it."""
    discrepancies = [
        {"value": name, "tool": ours, "verifier": theirs}
        for name, ours, theirs, *slack in checks
        if not _same(ours, theirs, *slack)
    ]
    return {
        "status": "fail" if discrepancies else "pass",
        "checked_values": [check[0] for check in checks],
        "discrepancies": discrepancies,
    }


def _same(ours, theirs, slack: float = 0.0) -> bool:
    if isinstance(ours, float) and isinstance(theirs, float):
        return math.isclose(ours, theirs, rel_tol=1e-9, abs_tol=slack)
    return ours == theirs


def _need(condition) -> None:
    if not condition:
        raise _NotSimple


def _column(expression: dict, frame: pd.DataFrame) -> str:
    _need(expression["class"] == "COLUMN_REF" and len(expression["column_names"]) == 1)
    asked = expression["column_names"][0]
    if asked in frame.columns:
        return asked
    found = [c for c in frame.columns if c.lower() == asked.lower()]
    _need(len(found) == 1)
    return found[0]


def _number(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _constant(expression: dict):
    _need(expression["class"] == "CONSTANT")
    literal = expression["literal"]
    if literal["kind"] == "STRING":
        return literal["text"]
    if literal["kind"] == "BOOLEAN":
        return literal["text"].lower() == "true"
    _need(literal["kind"] in ("INTEGER", "NUMERIC"))
    return float(literal["text"])


def _where(expression: dict, frame: pd.DataFrame) -> pd.Series:
    """The rows kept. As in SQL, a comparison with a missing value keeps nothing."""
    kind = expression["type"]
    if kind == "CONJUNCTION_AND":
        kept = pd.Series(True, index=frame.index)
        for child in expression["children"]:
            kept &= _where(child, frame)
        return kept
    if kind in ("OPERATOR_IS_NULL", "OPERATOR_IS_NOT_NULL"):
        (child,) = expression["children"]
        empty = frame[_column(child, frame)].isna()
        return empty if kind == "OPERATOR_IS_NULL" else ~empty
    _need(kind in COMPARE)
    series = frame[_column(expression["left"], frame)]
    value = _constant(expression["right"])
    if isinstance(value, (str, bool)):
        _need(kind in ("COMPARE_EQUAL", "COMPARE_NOTEQUAL"))
        if isinstance(value, bool):
            _need(pd.api.types.is_bool_dtype(series))
        else:
            _need(pd.api.types.is_string_dtype(series) or series.dtype == object)
    else:
        _need(_number(series))
    return series.notna() & COMPARE[kind](series, value).fillna(False).astype(bool)


def _plain(value):
    """A group key as one comparable value, whichever side it came from."""
    if pd.isna(value):
        return None
    if isinstance(value, str):
        return value
    return float(value)


def _aggregate(item: dict, frame: pd.DataFrame) -> tuple:
    """(function, column) of one aggregate in the SELECT list."""
    _need(item["class"] == "FUNCTION" and not item.get("filter"))
    _need(not (item.get("order_bys") or {}).get("orders"))
    function = item["function_name"].lower()
    if function == "count_star":
        return "count_star", None
    _need(function in ("sum", "avg", "count") and len(item["arguments"]) == 1)
    column = _column(item["arguments"][0]["expression"], frame)
    if item["distinct"]:
        _need(function == "count")
        function = "distinct"
    _need(function in ("count", "distinct") or _number(frame[column]))
    return function, column


def _value(function: str, column: str | None, rows: pd.DataFrame) -> tuple:
    """pandas' own figure, and how far from it rounding alone could put another."""
    if function == "count_star":
        return len(rows), 0.0
    values = rows[column]
    if function == "count":
        return int(values.count()), 0.0
    if function == "distinct":
        return int(values.nunique()), 0.0
    present = values.dropna().astype(float)
    if present.empty:
        return None, 0.0
    if function == "sum":
        return float(present.sum()), 1e-9 * float(present.abs().sum())
    return float(present.mean()), 1e-9 * float(present.abs().mean())


def _limit(node: dict) -> int | None:
    limit = None
    for modifier in node["modifiers"]:
        if modifier["type"] == "LIMIT_MODIFIER":
            _need(not modifier.get("offset"))
            limit = int(_constant(modifier["limit"]))
        else:
            _need(modifier["type"] == "ORDER_MODIFIER")  # order does not change a figure
    return limit


def _checks(node: dict, frame: pd.DataFrame, output: pd.DataFrame) -> list[tuple]:
    _need(node["type"] == "SELECT_NODE" and not node["cte_map"]["map"])
    source = node["from_table"]
    _need(source["type"] == "BASE_TABLE" and source["table_name"].lower() == "data")
    _need(not source.get("schema_name") and not source.get("sample") and not node.get("sample"))
    _need(not node.get("having") and not node.get("qualify"))
    groups = [_column(expression, frame) for expression in node["group_expressions"]]
    _need(node["group_sets"] in ([list(range(len(groups)))], [] if not groups else None))
    _need(not any(pd.api.types.is_datetime64_any_dtype(frame[g]) for g in groups))
    keys, aggregates = {}, {}  # position in the output -> group column, or (function, column)
    for position, item in enumerate(node["select_list"]):
        if item["class"] == "COLUMN_REF":
            keys[position] = _column(item, frame)
            _need(keys[position] in groups)
        else:
            aggregates[position] = _aggregate(item, frame)
    _need(aggregates and set(keys.values()) == set(groups))
    _need(len(output.columns) == len(node["select_list"]))
    rows = frame[_where(node["where_clause"], frame)] if node.get("where_clause") else frame
    limit = _limit(node)
    order = [keys[p] for p in keys]
    if order:
        parts = {
            tuple(_plain(v) for v in (key if isinstance(key, tuple) else (key,))): part
            for key, part in rows.groupby(order, dropna=False, observed=True)
        }
    else:
        parts = {(): rows}
    expected_rows = len(parts) if limit is None else min(limit, len(parts))
    checks = [("rows", len(output), expected_rows)]
    for row in output.itertuples(index=False, name=None):
        key = tuple(_plain(row[p]) for p in keys)
        label = ", ".join(str(k) for k in key)
        if key not in parts:
            checks.append((f"{label}: group", "returned", "not found"))
            continue
        for position, (function, column) in aggregates.items():
            theirs, slack = _value(function, column, parts[key])
            ours = row[position]
            ours = None if pd.isna(ours) else type(theirs or 0.0)(ours)
            name = str(output.columns[position])
            checks.append((f"{label}.{name}" if label else name, ours, theirs, slack))
    return checks
