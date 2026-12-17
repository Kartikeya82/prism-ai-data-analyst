"""Studio v2, Week 15: the join is one SQL text for DuckDB and local Spark. The Spark subset allows exactly the
join Studio writes (a LEFT JOIN of the main table with a named lookup on one equality) and refuses every other
join; neither engine can read a file the query does not name; and both give the numbers pandas gives.
"""

import pytest

from backend.data.duckdb_runner import UnsafeQuery, lookup_alias
from backend.engines import spark_status, sql_subset
from backend.execution.sandbox import ExecutionError
from backend.studio import runner, semantics
from backend.studio.spec import parse
from orchestration.tools import sql_tool
from tests.studio.linked import (  # noqa: F401  (fixtures)
    DIMENSIONS,
    FILTERS,
    TILES,
    accept_both,
    files,
    finished,
    joined,
    linked,
    rows,
    save,
    spec_body,
)

JOIN = 'FROM data LEFT JOIN customers ON "customer_id" = "customers.customer_id"'
LOOK = frozenset({"customers", "products"})
SELECT = 'SELECT COALESCE(CAST("customers.segment" AS STRING), \'Unknown\') AS label, SUM("amount") AS v0'


def check(sql: str, lookups=LOOK):
    sql_subset.check(sql, set(), lookups)


# --- the subset: exactly the supported shape ------------------------------------------------------------


def test_the_supported_join_is_allowed():
    check(f"{SELECT} {JOIN} GROUP BY 1 ORDER BY label ASC NULLS LAST")
    check(  # two lookups, each once
        f'{SELECT} {JOIN} LEFT JOIN products ON "product_id" = "products.product_id" GROUP BY 1'
    )


@pytest.mark.parametrize(
    "tail, why",
    [
        ('FROM data JOIN customers ON "customer_id" = "customers.customer_id"', "inner join"),
        ('FROM data RIGHT JOIN customers ON "customer_id" = "customers.customer_id"', "right join"),
        ('FROM data FULL JOIN customers ON "customer_id" = "customers.customer_id"', "full join"),
        ("FROM data CROSS JOIN customers", "cross join"),
        ("FROM data, customers", "comma join"),
        ("FROM data LEFT JOIN customers USING (customer_id)", "using"),
        ("FROM data NATURAL JOIN customers", "natural join"),
        ('FROM data ASOF JOIN customers ON "customer_id" >= "customers.customer_id"', "asof"),
        (
            'FROM data LEFT JOIN customers ON "customer_id" < "customers.customer_id"',
            "not equality",
        ),
        (
            'FROM data LEFT JOIN customers ON "customer_id" = "customers.customer_id" '
            'AND "amount" > 0',
            "two conditions",
        ),
        ('FROM data LEFT JOIN customers ON lower("customer_id") = "customers.customer_id"', "expr"),
        ('FROM data LEFT JOIN customers ON "customer_id" = "amount"', "no lookup column"),
        ('FROM data LEFT JOIN customers ON "customers.a" = "customers.customer_id"', "both lookup"),
        ('FROM data LEFT JOIN secrets ON "customer_id" = "secrets.customer_id"', "unnamed table"),
        ('FROM data LEFT JOIN customers c ON "customer_id" = "c.customer_id"', "alias"),
        ('FROM data LEFT JOIN main.customers ON "customer_id" = "customers.customer_id"', "schema"),
        (
            'FROM data LEFT JOIN customers ON "customer_id" = "customers.customer_id" '
            'LEFT JOIN customers ON "customer_id" = "customers.customer_id"',
            "the same table twice",
        ),
        (
            'FROM data LEFT JOIN customers ON "customer_id" = "customers.customer_id" '
            'LEFT JOIN products ON "customers.country" = "products.category"',
            "a chain",
        ),
        ('FROM data LEFT JOIN (SELECT * FROM customers) ON "customer_id" = "x"', "subquery"),
        ("FROM customers", "a lookup read alone"),
        ("FROM read_parquet('x.parquet')", "a file"),
    ],
)
def test_every_other_join_is_refused(tail, why):
    with pytest.raises(sql_subset.Unsupported):
        check(f"SELECT COUNT(*) AS n {tail}")


def test_without_lookups_the_rules_are_the_ones_before():
    sql_subset.check(
        "SELECT COUNT(*) AS n FROM data a JOIN data b ON a.x = b.x", set()
    )  # as before
    with pytest.raises(sql_subset.Unsupported):  # a lookup is no table unless a caller names it
        sql_subset.check(f"SELECT COUNT(*) AS n {JOIN}", set())
    with pytest.raises(sql_subset.Unsupported):  # and a named-lookup caller gets the strict rules
        check("SELECT COUNT(*) AS n FROM data a JOIN data b ON a.x = b.x")


def test_every_query_a_linked_dashboard_runs_is_inside_the_subset(linked):
    accept_both(linked)
    made = spec_body(linked, TILES, DIMENSIONS, FILTERS)
    spec = parse(made["body"])
    from backend.studio import state as states

    state = states.parse(spec, {"filters": {"f_segment": ["Consumer", "Unknown"]}})
    assert runner.unsupported_on_spark(spec, state, None) == []
    sql = semantics.tile_sql(
        spec, spec.tiles[1], states.conditions(spec, state, "by_segment"), state
    )
    assert 'LEFT JOIN "customers_unique" ON "customer_id" = "customers_unique.customer_id"' in sql
    assert '"customers_unique.segment"' in sql


# --- DuckDB reads only the tables it was given -------------------------------------------------------


def test_a_query_cannot_read_a_file_through_the_lookup_tables(linked):
    accept_both(linked)
    source = {
        "dataset_id": linked["dataset_id"],
        "lookups": {"products": linked["ids"]["products"]},
    }
    from backend.engines import strategy

    for sql in (
        "SELECT * FROM read_csv('x.csv')",
        "SELECT * FROM read_parquet('benchmarks/studio_linked/sales.parquet')",
        'SELECT COUNT(*) AS n FROM data JOIN "main"."customers_unique" ON true',
    ):
        with pytest.raises(Exception):
            strategy.run("run_sql_query", {"query": sql}, source)
    got = strategy.run(
        "run_sql_query",
        {
            "query": 'SELECT COUNT(*) AS n FROM data LEFT JOIN products ON "product_id" = "products.product_id"'
        },
        source,
    )[0]
    assert got["rows"] == [[6000]]


def test_an_alias_that_is_not_a_plain_name_is_refused():
    for bad in ('x"; DROP TABLE data; --', "Data", "data", "a b", ""):
        with pytest.raises(UnsafeQuery):
            lookup_alias(bad)
    assert lookup_alias("customers_2") == "customers_2"


def test_the_on_disk_path_gives_the_same_numbers(linked, files):
    """A Parquet file too big for memory is read from disk; the linked tables are read the same way."""
    from backend.analytics.ml import memory

    sql = (
        "SELECT COALESCE(CAST(\"customers.segment\" AS STRING), 'Unknown') AS label, "
        'SUM("amount") AS v0 FROM data LEFT JOIN customers ON "customer_id" = "customers.customer_id" '
        "GROUP BY 1 ORDER BY label ASC NULLS LAST"
    )
    paths = {"customers": str(files["customers_unique"])}
    here = sql_tool.query_file(sql, str(files["sales"]), paths)
    there = sql_tool.query_parquet_on_disk(sql, str(files["sales"]), memory.budget(), paths)
    assert here["rows"] == there["rows"] and here["row_count"] == 4
    assert there["recount"] is None
    plain = joined(linked)
    labels = plain["customers_unique.segment"].astype("string").fillna("Unknown")
    want = plain.groupby(labels)["amount"].sum()
    assert {r[0]: r[1] for r in there["rows"]} == pytest.approx(want.to_dict())


# --- DuckDB, local Spark and pandas agree --------------------------------------------------------------

needs_spark = pytest.mark.skipif(not spark_status.available(), reason="local Spark cannot run here")


@needs_spark
def test_spark_and_duckdb_give_the_same_linked_dashboard(linked):
    accept_both(linked)
    board = save(linked, TILES, DIMENSIONS, FILTERS)
    state = {"filters": {"f_segment": ["Consumer", "Unknown"], "f_category": ["Books", "Games"]}}
    on_duck = finished(board, state, "duckdb")
    on_spark = finished(board, state, "spark")
    assert on_spark["total"]["engine"] == "spark-local" and on_duck["total"]["engine"] == "duckdb"
    for tile_id, tile in on_duck.items():
        assert tile["status"] == on_spark[tile_id]["status"] == "done", on_spark[tile_id]
        if tile["kind"] == "kpi":
            assert on_spark[tile_id]["value"] == pytest.approx(tile["value"], rel=1e-9)
        else:
            a, b = rows(tile), rows(on_spark[tile_id])
            assert set(a) == set(b) and all(a[k] == pytest.approx(b[k], rel=1e-9) for k in a)
        assert on_spark[tile_id]["level"] == tile["level"] == "Verified", on_spark[tile_id][
            "checks"
        ]
    frame = joined(linked)
    keep = (
        frame["customers_unique.segment"].isin(["Consumer"])
        | frame["customers_unique.segment"].isna()
    )
    keep &= frame["products.category"].isin(["Books", "Games"])
    assert on_spark["total"]["value"] == pytest.approx(float(frame.loc[keep, "amount"].sum()))


@needs_spark
def test_spark_counts_unknown_the_same(linked):
    accept_both(linked)
    board = save(linked, TILES, DIMENSIONS, FILTERS)
    tiles = finished(board, None, "spark")
    assert rows(tiles["n_by_segment"])["Unknown"] == 190
    assert sum(rows(tiles["n_by_segment"]).values()) == 6000


@needs_spark
def test_spark_refuses_nothing_it_was_not_asked_to_join(linked):
    from backend.engines import strategy

    accept_both(linked)
    source = {
        "dataset_id": linked["dataset_id"],
        "lookups": {"products": linked["ids"]["products"]},
    }
    with pytest.raises(ExecutionError, match="same result as DuckDB"):
        strategy.run(
            "run_sql_query",
            {
                "query": 'SELECT COUNT(*) AS n FROM data JOIN products ON "product_id" = "products.product_id"'
            },
            source,
            "spark",
        )
    got, choice = strategy.run(
        "run_sql_query",
        {
            "query": 'SELECT COUNT(*) AS n FROM data LEFT JOIN products ON "product_id" = "products.product_id"'
        },
        source,
        "spark",
    )
    assert got["rows"] == [[6000]] and choice.label == "spark-local"


def test_the_pandas_join_is_one_row_per_main_row(linked):
    frame = joined(linked)
    assert len(frame) == 6000 and frame["customers_unique.segment"].isna().sum() == 190
