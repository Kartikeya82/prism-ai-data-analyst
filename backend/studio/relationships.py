"""Links between datasets (Studio v2, Week 14): a column of a main table (sales) that names a row of a lookup
table (customers).

Only many-to-one links are accepted: many rows of the main table to one row of the lookup. A lookup that
holds a key twice would count the main rows twice in any total, so such a link is refused, and the duplicate
keys are listed. Filters flow one way: from a lookup table to the main table. A main row whose key has no
row in the lookup (an orphan, or no key at all) is not dropped: it shows as "Unknown", so that the matched
rows and the Unknown rows always add up to the total, and this module proves it for every link it checks.

Every question is asked of one dataset at a time, in SQL that DuckDB and Spark both read (see
backend/engines/sql_subset.py). The lookup's keys are written into the query on the main table as an IN
list (at most MAX_KEYS of them), so no query reads two tables. Week 15 makes the planner join at query
time; the rules here (which rows a lookup value reaches) are what that join must reproduce.
"""

import math
import re

import pandas as pd

from backend.data import registry
from backend.engines import strategy
from backend.studio.semantics import _name, _text
from backend.studio.state import UNKNOWN

KEY_KINDS = ("categorical", "numeric")  # a date, a boolean or an amount cannot name a row
LISTED = 20  # duplicate or orphan keys named in an answer; the answer says how many more
DUPLICATES_SCANNED = 10_000  # duplicate keys counted; beyond this the answer says "at least"
MAX_KEYS = 20_000  # lookup keys that may be written into one query
NEARLY_UNIQUE = (
    0.9  # a lookup column is suggested as a key when this share of its values are different
)
SUGGEST_CHECKS = 20  # most links checked in one suggestion
REASON_KEYS = 5  # duplicate keys named in the sentence (the list holds LISTED)


class RelationshipError(Exception):
    """A request that cannot be answered at all (not a link that is refused)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


# --- pieces of SQL ---------------------------------------------------------------------------------


def _key(column: str, kind: str) -> str:
    """A key as text: a whole number is written without a decimal point, so that 5 and 5.0 are one key."""
    name = _name(column)
    return (
        f"CAST(CAST({name} AS BIGINT) AS STRING)"
        if kind == "numeric"
        else f"CAST({name} AS STRING)"
    )


def _profile_sql(column: str, kind: str) -> str:
    key, name = _key(column, kind), _name(column)
    broken = (
        f"COUNT(CASE WHEN {name} <> CAST({name} AS BIGINT) THEN 1 END)"
        if kind == "numeric"
        else "0"
    )
    return (
        f"SELECT COUNT(*) AS n, COUNT({key}) AS keyed, COUNT(DISTINCT {key}) AS different, "
        f"{broken} AS fractional FROM data"
    )


def _duplicates_sql(column: str, kind: str) -> str:
    key = _key(column, kind)
    return (
        f"SELECT {key} AS kv, COUNT(*) AS n FROM data WHERE {key} IS NOT NULL GROUP BY {key} "
        f"HAVING COUNT(*) > 1 ORDER BY n DESC, kv NULLS LAST LIMIT {DUPLICATES_SCANNED + 1}"
    )


def _keys_sql(column: str, kind: str) -> str:
    key = _key(column, kind)
    return f"SELECT DISTINCT {key} AS kv FROM data WHERE {key} IS NOT NULL"


def _known(column: str, kind: str, keys: list[str]) -> str:
    return f"{_key(column, kind)} IN ({', '.join(_text(k) for k in keys)})"


def _orphans_sql(column: str, kind: str, keys: list[str], measure: str | None) -> str:
    key, known = _key(column, kind), _known(column, kind, keys)
    parts = [
        "COUNT(*) AS total",
        f"COUNT(CASE WHEN {known} THEN 1 END) AS matched",
        f"COUNT(CASE WHEN {known} THEN NULL ELSE 1 END) AS unknown",
        f"COUNT(CASE WHEN {key} IS NULL THEN 1 END) AS missing_key",
        f"COUNT(DISTINCT CASE WHEN {known} THEN NULL ELSE {key} END) AS orphan_keys",
    ]
    if measure:
        m = _name(measure)
        parts += [
            f"SUM({m}) AS m_total",
            f"SUM(CASE WHEN {known} THEN {m} END) AS m_matched",
            f"SUM(CASE WHEN {known} THEN NULL ELSE {m} END) AS m_unknown",
        ]
    return f"SELECT {', '.join(parts)} FROM data"


def _orphan_keys_sql(column: str, kind: str, keys: list[str]) -> str:
    key = _key(column, kind)
    return (
        f"SELECT {key} AS kv, COUNT(*) AS n FROM data WHERE {key} IS NOT NULL AND "
        f"(CASE WHEN {_known(column, kind, keys)} THEN 0 ELSE 1 END) = 1 GROUP BY {key} "
        f"ORDER BY n DESC, kv NULLS LAST LIMIT {LISTED}"
    )


def _run(sql: str, dataset_id: str, prefer: str) -> tuple[list, str]:
    output, choice = strategy.run(
        "run_sql_query", {"query": sql}, {"dataset_id": dataset_id}, prefer
    )
    return output["rows"], choice.label


# --- looking at one end of a link --------------------------------------------------------------------


def _record(dataset_id: str) -> dict:
    record = registry.get(dataset_id) if isinstance(dataset_id, str) else None
    if record is None:
        raise RelationshipError(404, "That dataset is not in Prism.")
    return record


def _column(record: dict, name: str) -> dict:
    found = next((c for c in record["schema"]["columns"] if c["name"] == name), None)
    if found is None:
        raise RelationshipError(422, f"{record['name']} has no column '{name}'.")
    return found


def _profile(record: dict, column: dict, prefer: str) -> dict:
    row, engine = _run(_profile_sql(column["name"], column["type"]), record["id"], prefer)
    rows, keyed, different, fractional = row[0]
    return {
        "dataset_id": record["id"],
        "name": record["name"],
        "column": column["name"],
        "kind": column["type"],
        "rows": rows,
        "keyed": keyed,
        "distinct": different,
        "fractional": fractional,
        "engine": engine,
    }


def _duplicates(profile: dict, prefer: str) -> dict:
    found, _ = _run(
        _duplicates_sql(profile["column"], profile["kind"]), profile["dataset_id"], prefer
    )
    capped = len(found) > DUPLICATES_SCANNED
    total = min(len(found), DUPLICATES_SCANNED)
    return {
        "keys": [{"key": k, "rows": n} for k, n in found[:LISTED]],
        "total": total,
        "more": max(total - LISTED, 0),
        "at_least": capped,
    }


def _duplicate_reason(lookup: dict, main: dict, dups: dict) -> str:
    named = ", ".join(f"{d['key']} ({d['rows']} rows)" for d in dups["keys"][:REASON_KEYS])
    more = dups["total"] - min(REASON_KEYS, len(dups["keys"]))
    tail = f" and {more}{'+' if dups['at_least'] else ''} more" if more > 0 else ""
    return (
        f"{lookup['name']} holds the key '{lookup['column']}' more than once: {named}{tail}. A link to it "
        f"would count the rows of {main['name']} twice. Prism links many-to-one only (many rows of "
        f"{main['name']} to one row of {lookup['name']}); make each key appear once in {lookup['name']}."
    )


# --- checking a link -------------------------------------------------------------------------------------


def _same(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


def _orphans(
    main: dict, lookup: dict, measure: str | None, prefer: str
) -> tuple[dict, dict | None]:
    keys, _ = _run(_keys_sql(lookup["column"], lookup["kind"]), lookup["dataset_id"], prefer)
    known = sorted(row[0] for row in keys)
    row, engine = _run(
        _orphans_sql(main["column"], main["kind"], known, measure), main["dataset_id"], prefer
    )
    total, matched, unknown, missing, orphan_ids = row[0][:5]
    listed, _ = _run(
        _orphan_keys_sql(main["column"], main["kind"], known), main["dataset_id"], prefer
    )
    orphans = {
        "total": total,
        "matched": matched,
        "unknown": unknown,
        "adds_up": matched + unknown == total,  # counted separately, so this is a real check
        "missing_key": missing,
        "unmatched_key_rows": unknown - missing,
        "keys": [{"key": k, "rows": n} for k, n in listed],
        "key_total": orphan_ids,
        "more": max(orphan_ids - len(listed), 0),
        "shown_as": UNKNOWN,
        "engine": engine,
    }
    if not measure:
        return orphans, None
    whole, kept, lost = (float(v or 0) for v in row[0][5:8])
    return orphans, {
        "measure": measure,
        "total": whole,
        "matched": kept,
        "unknown": lost,
        "adds_up": _same(kept + lost, whole),
    }


def check(main: dict, lookup: dict, prefer: str = "auto", measure: str | None = None) -> dict:
    """Whether `main` (dataset_id, column) can be linked to `lookup` (dataset_id, column).

    The answer: ok, the reasons if not, cardinality (many_to_one or one_to_one), both ends with their row and
    key counts, the duplicate keys of the lookup, the orphans (rows of the main table with no match) and, when
    `measure` (a number column of the main table) is named, its total split into matched and Unknown.
    Raises RelationshipError for a dataset or column that does not exist.
    """
    ends = []
    for side in (main, lookup):
        record = _record(side.get("dataset_id"))
        ends.append((record, _column(record, str(side.get("column")))))
    (main_record, main_column), (lookup_record, lookup_column) = ends
    if measure is not None and _column(main_record, measure)["type"] != "numeric":
        raise RelationshipError(
            422, f"'{measure}' is not a number column, so it cannot be totalled."
        )
    answer = {
        "ok": False,
        "reasons": [],
        "cardinality": None,
        "duplicates": None,
        "orphans": None,
        "totals": None,
    }
    reasons = answer["reasons"]
    if main_record["id"] == lookup_record["id"]:
        reasons.append("A dataset cannot be linked to itself.")
    for record, column in ends:
        if column["type"] not in KEY_KINDS:
            reasons.append(
                f"'{column['name']}' in {record['name']} is a {column['type']} column; a key must be text or whole numbers."
            )
    if not reasons and main_column["type"] != lookup_column["type"]:
        reasons.append(
            f"'{main_column['name']}' ({main_column['type']}) and '{lookup_column['name']}' "
            f"({lookup_column['type']}) are different kinds of column, so their keys cannot be matched."
        )
    if reasons:
        return {
            **answer,
            "main": _plain(main_record, main_column),
            "lookup": _plain(lookup_record, lookup_column),
        }
    left, right = _profile(main_record, main_column, prefer), _profile(
        lookup_record, lookup_column, prefer
    )
    answer |= {"main": left, "lookup": right}
    for side in (left, right):
        if side["fractional"]:
            reasons.append(
                f"'{side['column']}' in {side['name']} holds fractions; a key must be text or whole numbers."
            )
    if right["keyed"] == 0:
        reasons.append(
            f"{right['name']} has no values in '{right['column']}', so there is nothing to link to."
        )
    if right["keyed"] > MAX_KEYS:
        reasons.append(
            f"{right['name']} has {right['keyed']:,} keys; Prism checks a link to at most {MAX_KEYS:,}."
        )
    if reasons:
        return answer
    if right["keyed"] > right["distinct"]:
        answer["duplicates"] = _duplicates(right, prefer)
        reasons.append(_duplicate_reason(right, left, answer["duplicates"]))
        return answer
    answer["cardinality"] = "one_to_one" if left["keyed"] == left["distinct"] else "many_to_one"
    answer["orphans"], answer["totals"] = _orphans(left, right, measure, prefer)
    answer["ok"] = True
    return answer


def _plain(record: dict, column: dict) -> dict:
    return {
        "dataset_id": record["id"],
        "name": record["name"],
        "column": column["name"],
        "kind": column["type"],
    }


# --- suggesting links --------------------------------------------------------------------------------------


def _stem(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def suggest(main_id: str, lookup_ids: list[str], prefer: str = "auto") -> list[dict]:
    """Links worth showing from `main_id` to each of the candidate datasets: a column with the same name
    (without regard to capitals, spaces and punctuation) and the same kind, whose values in the lookup are
    nearly all different. Each comes with its check, so a link that would double-count is shown refused. A
    link where no key of the main table is found in the lookup is not shown."""
    main = _record(main_id)
    found = []
    for lookup_id in lookup_ids:
        if lookup_id == main_id or len(found) >= SUGGEST_CHECKS:
            continue
        lookup = registry.get(lookup_id)
        if lookup is None:
            continue
        for mine in main["schema"]["columns"]:
            for theirs in lookup["schema"]["columns"]:
                if (
                    _stem(mine["name"]) != _stem(theirs["name"])
                    or mine["type"] != theirs["type"]
                    or mine["type"] not in KEY_KINDS
                    or len(found) >= SUGGEST_CHECKS
                ):
                    continue
                got = _profile(lookup, theirs, prefer)
                if got["keyed"] < 2 or got["distinct"] / got["keyed"] < NEARLY_UNIQUE:
                    continue  # a shared label (a country, a status), not a key
                result = check(
                    {"dataset_id": main_id, "column": mine["name"]},
                    {"dataset_id": lookup_id, "column": theirs["name"]},
                    prefer,
                )
                if result["ok"] and result["orphans"]["matched"] == 0:
                    continue  # the same name, but no key in common
                found.append(
                    {
                        "main": {"dataset_id": main_id, "column": mine["name"]},
                        "lookup": {"dataset_id": lookup_id, "column": theirs["name"]},
                        "check": result,
                    }
                )
    return found


# --- what an accepted link means --------------------------------------------------------------------


def filters_flow(links: list[dict], source: str, target: str) -> bool:
    """Whether a filter on dataset `source` reaches the rows of dataset `target`: only from the lookup of an
    accepted link to its main table."""
    return any(
        link["status"] == "accepted"
        and link["lookup"]["dataset_id"] == source
        and link["main"]["dataset_id"] == target
        for link in links
    )


def filtering_columns(
    links: list[dict], main_id: str, schemas: dict[str, list[dict]]
) -> dict[str, list[str]]:
    """For a main table: {lookup dataset: the columns of it that can filter the main table's rows}, over the
    accepted links. `schemas` maps a dataset id to its columns (dicts with a name)."""
    found: dict[str, list[str]] = {}
    for link in links:
        lookup = link["lookup"]["dataset_id"]
        if (
            link["status"] == "accepted"
            and link["main"]["dataset_id"] == main_id
            and lookup in schemas
        ):
            found[lookup] = [c["name"] for c in schemas[lookup]]
    return found


def reached_rows(
    main: pd.DataFrame, lookup: pd.DataFrame, link: dict, column: str, values: list[str]
) -> pd.Series:
    """The main rows a filter on `column` of the lookup keeps when it allows `values`: the rows whose key
    names a lookup row with one of the values. "Unknown" stands for a lookup row with no value in `column`
    and for a main row with no lookup row (an orphan, or no key). This is the meaning a join must reproduce.
    """
    keys = main[link["main"]["column"]].astype("string")
    names = lookup[link["lookup"]["column"]].astype("string")
    shown = lookup[column].astype("string").fillna(UNKNOWN)
    allowed = {str(v) for v in values}
    reached = keys.isin(set(names[shown.isin(allowed)].dropna())) & keys.notna()
    if UNKNOWN in allowed:
        reached |= ~(keys.isin(set(names.dropna())) & keys.notna())
    return reached.astype(bool)


# --- a saved decision, as the page sees it ------------------------------------------------------------


def describe(link: dict) -> dict:
    """A stored link with where its two datasets are now: `stale` when either one has a new version since the
    link was checked, `missing` when one is gone."""
    out = {**link, "main": dict(link["main"]), "lookup": dict(link["lookup"]), "missing": []}
    for side in ("main", "lookup"):
        record = registry.get(link[side]["dataset_id"])
        if record is None:
            out["missing"].append(link[side]["dataset_id"])
            out[side]["current_version"] = None
        else:
            out[side]["name"] = record["name"]
            out[side]["current_version"] = registry.version_id(record)
    out["stale"] = bool(out["missing"]) or any(
        out[side]["version"] != out[side]["current_version"] for side in ("main", "lookup")
    )
    return out
