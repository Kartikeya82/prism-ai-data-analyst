"""Review of Studio Week 13 on Spark: the hierarchy check was only shown to be inside the Spark subset, never
run on Spark. Here it runs on local Spark and on DuckDB, on both datasets (the hard one has missing parents
and region spellings that differ only by capitals), and the answers must be the same."""

import pytest

from backend.engines import spark_status, strategy
from backend.studio import hierarchies
from tests.studio.test_studio_pages import paged  # noqa: F401 (the fixture is used by name)

if not spark_status.available():
    pytest.skip(spark_status.status()["reason"], allow_module_level=True)


@pytest.mark.parametrize(
    "levels", [["category", "product"], ["region", "product"], ["product", "region"]]
)
def test_the_hierarchy_check_is_the_same_on_spark_and_duckdb(paged, monkeypatch, levels):
    source = {"dataset_id": paged["dataset_id"]}
    answers = {}
    for engine in ("duckdb", "spark"):

        def run(sql, source, engine=engine):
            output, choice = strategy.run("run_sql_query", {"query": sql}, source, engine)
            assert choice.engine.name.startswith(engine), choice
            return output["rows"]

        monkeypatch.setattr(hierarchies, "_run", run)
        answers[engine] = hierarchies.check(levels, source)
    assert answers["spark"] == answers["duckdb"]
