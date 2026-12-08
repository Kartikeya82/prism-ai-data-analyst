"""A random sample of one PostgreSQL table, so that questions can be asked about it.

The connection is read-only. Nothing about it is kept: only the database name, the table name and
the sampled rows.
"""

from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal, TypedDict

import pandas as pd
from psycopg import sql

from backend.data.connections import connect_postgres, list_tables
from backend.data.schema import tidy

SAMPLE_ROWS = 500
# Above this many rows (by the database's estimate) the table is not counted or shuffled whole.
LARGE = 100_000


class SampleInfo(TypedDict):
    database: str
    table: str
    sampled_rows: int
    table_rows: int
    approximate: bool  # table_rows is the database's estimate
    whole_table: bool
    left_out: list[str]  # columns of nested or binary values


def load_from_postgres(
    connection_string: str,
    table: str,
    sample_rows: int = SAMPLE_ROWS,
    strategy: Literal["random"] = "random",
) -> tuple[pd.DataFrame, SampleInfo]:
    if strategy != "random":
        raise ValueError("Only random sampling is available.")
    with closing(connect_postgres(connection_string)) as connection:
        connection.execute("SET statement_timeout = '30s'")
        # Only a name the database itself lists goes into a query, and then quoted.
        if table not in list_tables(connection):
            raise LookupError(f"There is no table named {table} in {connection.info.dbname}.")
        schema, name = table.split(".", 1)
        target = sql.Identifier(schema, name)
        kind, estimate = connection.execute(
            "SELECT c.relkind, c.reltuples FROM pg_class c JOIN pg_namespace n "
            "ON n.oid = c.relnamespace WHERE n.nspname = %s AND c.relname = %s",
            (schema, name),
        ).fetchone()
        large = kind in ("r", "m", "p") and estimate >= LARGE
        connection.execute("SELECT setseed(0.42)")
        rows, columns = [], []
        if large:
            percent = min(100.0, 300.0 * sample_rows / estimate)
            cursor = connection.execute(
                sql.SQL(
                    "SELECT * FROM {} TABLESAMPLE BERNOULLI ({}) REPEATABLE (42) "
                    "ORDER BY random() LIMIT {}"
                ).format(target, sql.Literal(percent), sql.Literal(sample_rows))
            )
            rows, columns = cursor.fetchall(), [d.name for d in cursor.description]
        if len(rows) < sample_rows:  # a small table, a view, or a stale estimate
            cursor = connection.execute(
                sql.SQL("SELECT * FROM {} ORDER BY random() LIMIT {}").format(
                    target, sql.Literal(sample_rows)
                )
            )
            rows, columns = cursor.fetchall(), [d.name for d in cursor.description]
        if large:
            total = int(estimate)
        else:
            total = connection.execute(
                sql.SQL("SELECT count(*) FROM {}").format(target)
            ).fetchone()[0]
        database = connection.info.dbname
    frame, left_out = _frame(rows, columns)
    info: SampleInfo = {
        "database": database,
        "table": table,
        "sampled_rows": len(frame),
        "table_rows": max(total, len(frame)),
        "approximate": large,
        "whole_table": not large and total <= len(frame),
        "left_out": left_out,
    }
    return frame, info


def _nested(value) -> bool:
    return isinstance(value, (dict, list, tuple, bytes, memoryview))


def _plain(value):
    """A value as a file would hold it."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value
    if isinstance(value, date):
        return value
    return str(value)  # identifiers, times of day, intervals, addresses


def _frame(rows: list[tuple], columns: list[str]) -> tuple[pd.DataFrame, list[str]]:
    values = list(zip(*rows)) if rows else [()] * len(columns)
    kept, left_out = {}, []
    for name, column in zip(columns, values):
        if any(_nested(v) for v in column):
            left_out.append(name)
        else:
            kept[name] = [_plain(v) for v in column]
    if not kept:
        raise ValueError("Every column in this table holds nested or binary data.")
    return tidy(pd.DataFrame(kept)), left_out
