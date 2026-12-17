"""User-declared hierarchies (Studio v2, Week 13): category, then sub-category.

A hierarchy is only sound if every value of a lower level belongs to exactly one value of the level
above it. This module checks that against the data, with one SQL text that DuckDB and Spark both read,
and says which child values break it. Prism proposes a hierarchy only when the check passes.

A missing parent counts as the value "Unknown" (as everywhere in Studio); rows whose child is missing
are left out of the check, since a missing child is not a value that could belong to two parents.
"""

from backend.engines import strategy
from backend.studio.semantics import _name, _text
from backend.studio.state import UNKNOWN

LISTED = 50  # child values named in a refusal; the answer says when there are more
PAIR_LIMIT = 30  # pairs of columns tried when proposing
PROPOSE_COLUMNS = 6  # category columns with the most values that are compared when proposing


def _breaking_sql(parent: str, child: str) -> str:
    p, c = f"COALESCE(CAST({_name(parent)} AS STRING), {_text(UNKNOWN)})", _name(child)
    return (
        f"SELECT CAST({c} AS STRING) AS child, COUNT(DISTINCT {p}) AS parents FROM data "
        f"WHERE {c} IS NOT NULL GROUP BY CAST({c} AS STRING) HAVING COUNT(DISTINCT {p}) > 1 "
        f"ORDER BY parents DESC NULLS LAST, child NULLS LAST LIMIT {LISTED + 1}"  # NULLS: Spark's subset
    )


def _parents_sql(parent: str, child: str, children: list[str]) -> str:
    p, c = f"COALESCE(CAST({_name(parent)} AS STRING), {_text(UNKNOWN)})", _name(child)
    listed = ", ".join(_text(v) for v in children)
    return (
        f"SELECT CAST({c} AS STRING) AS child, {p} AS parent, COUNT(*) AS rows FROM data "
        f"WHERE CAST({c} AS STRING) IN ({listed}) GROUP BY CAST({c} AS STRING), {p} "
        "ORDER BY child NULLS LAST, parent NULLS LAST"
    )


def _run(sql: str, source: dict) -> list:
    return strategy.run("run_sql_query", {"query": sql}, source)[0]["rows"]


def check_pair(parent: str, child: str, source: dict) -> dict:
    """{"parent", "child", "ok", "breaking": [{"child", "parents", "rows": {parent: rows}}], "more"}"""
    found = _run(_breaking_sql(parent, child), source)
    more = len(found) > LISTED
    names = [row[0] for row in found[:LISTED]]
    parents: dict[str, dict[str, int]] = {n: {} for n in names}
    if names:
        for kid, up, rows in _run(_parents_sql(parent, child, names), source):
            parents[kid][up] = rows
    breaking = [{"child": n, "parents": sorted(parents[n]), "rows": parents[n]} for n in names]
    return {"parent": parent, "child": child, "ok": not names, "breaking": breaking, "more": more}


def check(levels: list[str], source: dict) -> dict:
    """Check every neighbouring pair of `levels` (broadest first). The answer holds a sentence a person
    can read, and the child values that break each pair."""
    pairs = [check_pair(levels[i], levels[i + 1], source) for i in range(len(levels) - 1)]
    bad = [p for p in pairs if not p["ok"]]
    return {
        "ok": not bad,
        "levels": levels,
        "pairs": pairs,
        "reasons": [reason(p) for p in bad],
    }


def reason(pair: dict) -> str:
    shown = "; ".join(
        f"{b['child']} is under {' and '.join(b['parents'])}" for b in pair["breaking"][:5]
    )
    more = " and more" if pair["more"] or len(pair["breaking"]) > 5 else ""
    return (
        f"'{pair['child']}' does not sit under exactly one '{pair['parent']}': "
        f"{shown}{more}. A hierarchy needs every {pair['child']} to belong to one {pair['parent']}."
    )


def propose(columns: list[dict], source: dict) -> list[dict]:
    """Hierarchies the data supports: a pair of category columns where every value of the finer column
    belongs to exactly one value of the coarser. Only passing pairs are returned."""
    names = [c["name"] for c in columns if c["type"] == "categorical"]
    counts = {n: _count(n, source) for n in names}
    ranked = sorted((n for n in names if counts[n] > 1), key=lambda n: counts[n])
    ranked = ranked[:PROPOSE_COLUMNS]
    found, tried = [], 0
    for i, parent in enumerate(ranked):
        for child in ranked[i + 1 :]:
            if counts[child] <= counts[parent] or tried >= PAIR_LIMIT:
                continue  # a finer level has more values than the coarser
            tried += 1
            if check_pair(parent, child, source)["ok"]:
                found.append({"levels": [parent, child]})
    return found


def _count(column: str, source: dict) -> int:
    return _run(f"SELECT COUNT(DISTINCT {_name(column)}) FROM data", source)[0][0]
