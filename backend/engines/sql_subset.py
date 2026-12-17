"""The SQL that Spark may run for Prism. Queries are written for DuckDB and never translated; this
checks that one uses only features whose Spark result is the same, and says what the first
unsupported feature is. DuckDB parses the query (json_serialize_sql); nothing here executes it.

Allowed: one SELECT on the table `data` (joins of `data` with itself), WHERE, GROUP BY, HAVING,
ORDER BY, LIMIT, DISTINCT, CASE, CAST, comparisons, AND/OR/NOT, IS NULL, BETWEEN, IN, LIKE, + - * / %
and || , and the functions below (year, quarter and month were added for Studio, and quantile_cont, written percentile_cont(p) WITHIN GROUP (ORDER BY x), for the Studio box plot: both engines interpolate linearly between the two nearest values; see tests/studio/test_studio_spark.py). An ascending ORDER BY needs NULLS FIRST or NULLS LAST when its
column holds nulls: the engines default differently (descending order agrees).

Linked tables (Studio, Week 15): when the caller names the lookup tables a query may read (`lookups`), the
only join allowed is the one Studio writes: `data LEFT JOIN lookup ON column = lookup_column`, one
equality of two plain columns, each lookup table joined once, and every other join (inner, right, full,
cross, USING, NATURAL, ASOF, a comma, a join of anything but a named lookup, a condition that is not one
equality) is refused. A lookup's columns are named `lookup.column`. Without `lookups` nothing changes.
"""

import json

import duckdb

FUNCTIONS = {
    "count", "count_star", "sum", "avg", "min", "max", "abs", "round", "lower", "upper", "coalesce",
    "length", "md5", "row_number", "rank", "dense_rank", "lag", "lead", "year", "quarter", "month",
    "quantile_cont",
    "+", "-", "*", "/", "%", "||", "~~", "!~~",
}  # fmt: skip
CLASSES = {
    "COLUMN_REF", "CONSTANT", "FUNCTION", "COMPARISON", "CONJUNCTION", "CASE", "OPERATOR", "CAST",
    "STAR", "WINDOW", "BETWEEN", "TYPE",
}  # fmt: skip
MODIFIERS = {"ORDER_MODIFIER", "LIMIT_MODIFIER", "DISTINCT_MODIFIER"}


class Unsupported(Exception):
    pass


def check(
    query: str, nullable: set[str] | None = None, lookups: frozenset[str] | None = None
) -> None:
    """Raise Unsupported, naming the first feature Spark may not run the same way.

    `nullable` is the set of columns that hold nulls, or may (None: every column may). `lookups` is the
    set of linked tables the query may join (None: no linked tables, and the rules as before).
    """
    found = duckdb.connect().execute("SELECT json_serialize_sql(?)", [query]).fetchone()[0]
    tree = json.loads(found)
    if tree.get("error"):
        raise Unsupported(tree.get("error_message", "the query could not be read"))
    node = tree["statements"][0]["node"]
    if node["type"] != "SELECT_NODE":
        raise Unsupported("only a single SELECT (no UNION or other set operations)")
    _select(node, nullable, lookups)


def _select(node: dict, nullable: set[str] | None, lookups: frozenset[str] | None) -> None:
    if node["cte_map"]["map"]:
        raise Unsupported("WITH (common table expressions)")
    if node.get("sample") or node.get("qualify"):
        raise Unsupported("QUALIFY and TABLESAMPLE")
    if node.get("group_sets") and len(node["group_sets"]) > 1:
        raise Unsupported("GROUPING SETS")
    _from(node["from_table"]) if lookups is None else _linked_from(node["from_table"], lookups)
    aliases = {}
    for item in node["select_list"]:
        _expression(item)
        if item.get("alias"):
            aliases[item["alias"]] = item
    for part in ("where_clause", "having"):
        if node.get(part):
            _expression(node[part])
    for expression in node.get("group_expressions") or []:
        _expression(expression)
    for modifier in node["modifiers"]:
        if modifier["type"] not in MODIFIERS:
            raise Unsupported(modifier["type"].replace("_MODIFIER", "").lower())
        if modifier["type"] == "DISTINCT_MODIFIER" and modifier.get("distinct_on_targets"):
            raise Unsupported("DISTINCT ON")
        if modifier["type"] == "LIMIT_MODIFIER" and modifier.get("offset"):
            raise Unsupported("OFFSET")
        for order in modifier.get("orders", []):
            _order(order, aliases, nullable)


def _from(table: dict) -> None:
    if table["type"] == "EMPTY":
        return
    if table["type"] == "BASE_TABLE":
        if table["table_name"] != "data":
            raise Unsupported(f"the table {table['table_name']} (only `data` exists)")
    elif table["type"] == "JOIN":
        _from(table["left"])
        _from(table["right"])
        if table.get("condition"):
            _expression(table["condition"])
    else:
        raise Unsupported(f"{table['type'].replace('_', ' ').lower()} in FROM")


def _linked_from(table: dict, lookups: frozenset[str], joined: set[str] | None = None) -> None:
    """FROM with linked tables: `data`, then LEFT JOIN of each named lookup on one equality of two columns."""
    joined = set() if joined is None else joined
    if table["type"] == "BASE_TABLE":
        if table["table_name"] != "data" or table["schema_name"] or table["alias"]:
            raise Unsupported(f"the table {table['table_name']} (only `data` exists, unaliased)")
        return
    if table["type"] != "JOIN":
        raise Unsupported(f"{table['type'].replace('_', ' ').lower()} in FROM")
    if table["join_type"] != "LEFT" or table["ref_type"] != "REGULAR" or table["using_columns"]:
        raise Unsupported("a join other than a LEFT JOIN of a linked table on one equality")
    _linked_from(table["left"], lookups, joined)
    right = table["right"]
    name = right.get("table_name")
    if (
        right["type"] != "BASE_TABLE"
        or name not in lookups
        or right["schema_name"]
        or right["alias"]
        or name in joined
    ):
        raise Unsupported(f"a join with {name or 'anything'} (only each linked table, once)")
    joined.add(name)
    on = table.get("condition")
    if not on or on["class"] != "COMPARISON" or on["type"] != "COMPARE_EQUAL":
        raise Unsupported("a join condition that is not one equality of two columns")
    ends = [on["left"], on["right"]]
    if any(e["class"] != "COLUMN_REF" or len(e["column_names"]) != 1 for e in ends):
        raise Unsupported("a join condition that is not one equality of two columns")
    theirs = [e["column_names"][0].startswith(f"{name}.") for e in ends]
    if sorted(theirs) != [False, True]:
        raise Unsupported(
            f"a join on {name} that does not equal one of its columns to a column of data"
        )
    mine = ends[theirs.index(False)]["column_names"][0]
    if any(mine.startswith(f"{other}.") for other in lookups):
        raise Unsupported("a join of a linked table to another linked table (no chains)")


def _expression(node) -> None:
    if isinstance(node, list):
        for item in node:
            _expression(item)
        return
    if not isinstance(node, dict):
        return
    kind = node.get("class")
    if kind is not None:
        if kind not in CLASSES:
            raise Unsupported(kind.lower().replace("_", " "))
        if kind in ("FUNCTION", "WINDOW") and node["function_name"] not in FUNCTIONS:
            raise Unsupported(f"the function {node['function_name']}")
        if kind == "CAST" and node.get("try_cast"):
            raise Unsupported("TRY_CAST")
        if kind in ("FUNCTION", "WINDOW") and node.get("filter"):
            raise Unsupported("FILTER on an aggregate")
    for value in node.values():
        if isinstance(value, (dict, list)):
            _expression(value)


def _columns(node) -> set[str]:
    found = set()
    if isinstance(node, dict):
        if node.get("class") == "COLUMN_REF":
            found.add(node["column_names"][-1])
        for value in node.values():
            found |= _columns(value)
    elif isinstance(node, list):
        for value in node:
            found |= _columns(value)
    return found


def _order(order: dict, aliases: dict, nullable: set[str] | None) -> None:
    _expression(order["expression"])
    if order["type"] != "ASCENDING" and order["type"] != "ORDER_DEFAULT":
        return  # descending: both engines put nulls last
    if order.get("null_order") in ("NULLS_FIRST", "NULLS FIRST", "NULLS_LAST", "NULLS LAST"):
        return
    expression = order["expression"]
    if expression["class"] == "COLUMN_REF" and expression["column_names"][-1] in aliases:
        expression = aliases[
            expression["column_names"][-1]
        ]  # ORDER BY an alias: look at what it is
    names = _columns(expression)
    if nullable is None or names & nullable:
        raise Unsupported(
            f"ORDER BY {', '.join(sorted(names)) or 'this expression'} without NULLS FIRST or "
            "NULLS LAST (the column may hold nulls, and Spark and DuckDB sort them differently)"
        )
