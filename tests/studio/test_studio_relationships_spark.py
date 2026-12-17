"""Studio v2, Week 14 on Spark: the duplicate and orphan counts of a link are the same on local Spark and on
DuckDB (one SQL text for both), and every query the check writes stays inside the subset Spark may run.
"""

import pytest

from backend.engines import spark_status, sql_subset
from backend.studio import relationships as rel
from tests.studio.test_studio_relationships import (  # noqa: F401  (fixtures)
    URL,
    check,
    customer_link,
    files,
    linked,
    product_link,
)

KEYS = ["C0001", "it's", "C0003"]


def test_the_link_queries_are_inside_the_spark_subset():
    for kind in ("categorical", "numeric"):
        for sql in (
            rel._profile_sql("customer_id", kind),
            rel._duplicates_sql("customer_id", kind),
            rel._keys_sql("customer_id", kind),
            rel._orphans_sql("customer_id", kind, KEYS, "amount"),
            rel._orphans_sql("customer_id", kind, KEYS, None),
            rel._orphan_keys_sql("customer_id", kind, KEYS),
        ):
            sql_subset.check(sql, set())


needs_spark = pytest.mark.skipif(not spark_status.available(), reason="local Spark cannot run here")


@needs_spark
def test_spark_and_duckdb_give_the_same_duplicates_and_orphans(linked):
    for link in (
        customer_link(linked, "customers"),
        customer_link(linked),
        product_link(linked),
    ):
        duck = check(linked, link, engine="duckdb", measure="amount")
        spark = check(linked, link, engine="spark", measure="amount")
        assert spark["main"]["engine"] == "spark-local" and duck["main"]["engine"] == "duckdb"
        assert spark["ok"] == duck["ok"] and spark["reasons"] == duck["reasons"]
        assert spark["cardinality"] == duck["cardinality"]
        assert spark["duplicates"] == duck["duplicates"]
        for key in (
            "total",
            "matched",
            "unknown",
            "missing_key",
            "unmatched_key_rows",
            "key_total",
            "more",
            "keys",
        ):
            assert (spark["orphans"] or {}).get(key) == (duck["orphans"] or {}).get(key), key
        if duck["totals"]:
            for part in ("total", "matched", "unknown"):
                assert spark["totals"][part] == pytest.approx(duck["totals"][part], rel=1e-9)
            assert spark["totals"]["adds_up"] is True
