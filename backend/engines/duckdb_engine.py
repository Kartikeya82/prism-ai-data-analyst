"""DuckDB: runs SQL questions on Prism's typed reading of the file (user's choice, Phase 1)."""

import codecs
import csv
from pathlib import Path

import duckdb
import pandas as pd

from backend.analytics.ml.trainer import SEED
from backend.engines.base import ExecutionEngine, run_tool
from backend.execution.sandbox import ExecutionError


class DuckDBEngine(ExecutionEngine):
    name = "duckdb"

    def profile(self, dataset: dict, options: dict) -> dict:
        raise ExecutionError("Profiling runs on the pandas engine.")

    def execute_sql(self, query: str, dataset: dict) -> dict:
        try:
            return run_tool("run_sql_query", {"query": query}, dataset)
        except duckdb.Error as error:
            # Same text as before, so the answer shows the same message.
            raise ExecutionError(str(error)) from None

    def execute_sql_on_disk(self, query: str, dataset: dict) -> dict:
        """SQL on a Parquet file too big to load: read from disk, not recounted."""
        from backend.analytics.ml import memory
        from backend.data import registry
        from backend.execution import sandbox
        from orchestration.tools.sql_tool import lookup_paths, query_parquet_on_disk

        record = registry.get(dataset["dataset_id"])
        try:
            paths = lookup_paths(dataset["lookups"]) if dataset.get("lookups") else None
            return sandbox.run(
                query_parquet_on_disk, query, record["path"], memory.budget(), paths
            )["result"]
        except duckdb.Error as error:
            raise ExecutionError(str(error)) from None

    def transform(self, dataset: dict, operations: dict) -> dict:
        raise ExecutionError("Data preparation runs on the pandas engine.")

    def train_model(self, dataset: dict, config: dict) -> dict:
        raise ExecutionError("Models are trained on the pandas engine.")

    def get_capabilities(self) -> dict:
        return {"engine": self.name, "operations": {"execute_sql": frozenset({"run_sql_query"})}}


# What pandas reads as a gap in a CSV file, so that a sample read here has the same gaps.
NA_WORDS = [
    "", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN",
    "<NA>", "N/A", "NA", "NULL", "NaN", "None", "n/a", "nan", "null",
]  # fmt: skip


def source(path: Path) -> tuple[str, list] | None:
    """The FROM clause that reads a CSV or Parquet file, and its parameters; None for any other
    file, or a text file that is not UTF-8 (those are read by the usual reader instead). CSV
    values are all text, as the usual reader has them, and are typed afterwards."""
    suffix = path.suffix.lower()
    if suffix == ".parquet":
        return "read_parquet(?)", [str(path)]
    if suffix != ".csv":
        return None
    with path.open("rb") as file:
        head = file.read(64 * 1024)
    if head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return None
    try:
        sample = head.decode("utf-8-sig")
    except UnicodeDecodeError:
        if len(head) < 64 * 1024:
            return None
        sample = head.decode("utf-8-sig", errors="ignore")  # cut inside a character
    sample = sample[: sample.rfind("\n") + 1] or sample
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = ","
    return (
        "read_csv(?, all_varchar=true, header=true, delim=?, nullstr=?)",
        [str(path), delimiter, NA_WORDS],
    )


def _connect(memory_bytes: int) -> duckdb.DuckDBPyConnection:
    """One thread, so that a sample with a seed is the same every time."""
    con = duckdb.connect()
    con.execute("SET threads TO 1")
    con.execute(f"SET memory_limit='{max(memory_bytes // 2**20, 256)}MB'")
    return con


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def shape(path: Path, target: str, categorical: list[str], memory_bytes: int) -> dict | None:
    """Rows in the file and, for each text column named, about how many distinct values it has;
    None if DuckDB cannot read the file."""
    found = source(path)
    if found is None:
        return None
    sql, params = found
    columns = "".join(f", approx_count_distinct({_quote(c)})" for c in categorical)
    try:
        row = (
            _connect(memory_bytes)
            .execute(f"SELECT count(*){columns} FROM {sql}", params)
            .fetchone()
        )
    except duckdb.Error:
        return None
    return {"rows": int(row[0]), "distinct": dict(zip(categorical, (int(v) for v in row[1:])))}


def class_counts(path: Path, target: str, memory_bytes: int) -> dict:
    """Rows of each value of the target (gaps not counted), by value as the file holds it."""
    sql, params = source(path)
    t = _quote(target)
    rows = (
        _connect(memory_bytes)
        .execute(f"SELECT {t}, count(*) FROM {sql} WHERE {t} IS NOT NULL GROUP BY 1", params)
        .fetchall()
    )
    return {value: int(n) for value, n in rows}


def sample_classes(path: Path, target: str, quota: dict, memory_bytes: int) -> pd.DataFrame:
    """The rows of each class drawn at random, a quota for each, in one table. The file is read by
    DuckDB: only the sampled rows ever reach pandas."""
    sql, params = source(path)
    t, con, parts = _quote(target), _connect(memory_bytes), []
    for value, n in quota.items():
        # The filter is in a subquery: a sample is drawn before a WHERE of the same query.
        query = (
            f"SELECT * FROM (SELECT * FROM {sql} WHERE {t} = ?) "
            f"USING SAMPLE reservoir({int(n)} ROWS) REPEATABLE ({SEED})"
        )
        parts.append(con.execute(query, [*params, value]).df())
    return pd.concat(parts, ignore_index=True)


def sample_rows(path: Path, target: str, n: int, memory_bytes: int) -> pd.DataFrame:
    """`n` rows chosen at random among those that have a target."""
    sql, params = source(path)
    t = _quote(target)
    query = (
        f"SELECT * FROM (SELECT * FROM {sql} WHERE {t} IS NOT NULL) "
        f"USING SAMPLE reservoir({int(n)} ROWS) REPEATABLE ({SEED})"
    )
    return _connect(memory_bytes).execute(query, params).df()


def recent_rows(path: Path, date_col: str, columns: list[str], n: int, memory_bytes: int):
    """The `n` rows with the latest dates, as a table of `columns`; None if the dates in the file
    are not ones DuckDB reads as they stand (then the usual reader is used)."""
    found = source(path)
    if found is None:
        return None
    sql, params = found
    d, kept = _quote(date_col), ", ".join(_quote(c) for c in columns)
    con = _connect(memory_bytes)
    try:
        counts = con.execute(
            f"SELECT count({d}), count(TRY_CAST({d} AS TIMESTAMP)) FROM {sql}", params
        ).fetchone()
        if counts[0] != counts[1]:
            return None
        return con.execute(
            f"SELECT {kept} FROM {sql} WHERE {d} IS NOT NULL "
            f"ORDER BY TRY_CAST({d} AS TIMESTAMP) DESC LIMIT {int(n)}",
            params,
        ).df()
    except duckdb.Error:
        return None
