"""Plan v4, Stage 1: every tool runs through an execution engine."""

import inspect

import pytest

from backend.engines import base, strategy
from backend.engines.duckdb_engine import DuckDBEngine
from backend.engines.pandas_engine import PandasEngine
from backend.execution.sandbox import ExecutionError
from orchestration import graph
from orchestration.tools.registry import TOOLS

SOURCE = {"dataset_id": "x"}


@pytest.mark.parametrize("engine", [DuckDBEngine, PandasEngine])
def test_an_engine_implements_the_whole_interface(engine):
    assert not inspect.isabstract(engine)
    capabilities = engine().get_capabilities()
    assert set(capabilities["operations"]) <= set(base.OPERATIONS)


def test_every_registered_tool_has_exactly_one_engine():
    for name in TOOLS:
        owners = [
            (engine.name, operation)
            for engine in strategy.ENGINES
            for operation, tools in engine.get_capabilities()["operations"].items()
            if name in tools
        ]
        assert len(owners) == 1, (name, owners)


def test_no_engine_claims_a_tool_that_is_not_registered():
    for engine in strategy.ENGINES:
        for tools in engine.get_capabilities()["operations"].values():
            assert tools <= set(TOOLS), tools - set(TOOLS)


def test_sql_goes_to_duckdb_and_the_rest_to_pandas():
    assert strategy.pick("run_sql_query").engine.name == "duckdb"
    assert strategy.pick("run_sql_query").operation == "execute_sql"
    assert strategy.pick("compare_models").engine is strategy.ENGINES[1]
    assert strategy.pick("compare_models").operation == "train_model"
    assert strategy.pick("describe_dataset").operation == "profile"
    assert strategy.pick("scale_numeric").operation == "transform"


def test_an_unknown_tool_has_no_engine():
    with pytest.raises(ExecutionError):
        strategy.pick("drop_table")


def test_an_engine_refuses_a_tool_that_is_not_its_own():
    with pytest.raises(ExecutionError):
        PandasEngine().profile(SOURCE, {"tool": "compare_models"})
    with pytest.raises(ExecutionError):
        DuckDBEngine().profile(SOURCE, {"tool": "describe_dataset"})


def test_the_strategy_hands_arguments_to_the_tool(monkeypatch):
    seen = []

    def fake(tool, arguments, dataset):
        seen.append((tool, arguments, dataset))
        return {"ok": True}

    monkeypatch.setattr("backend.engines.pandas_engine.run_tool", fake)
    monkeypatch.setattr("backend.engines.duckdb_engine.run_tool", fake)
    assert strategy.run("describe_dataset", {"a": 1}, SOURCE)[0] == {"ok": True}
    assert strategy.run("run_sql_query", {"query": "select 1"}, SOURCE)[0] == {"ok": True}
    assert seen == [
        ("describe_dataset", {"a": 1}, SOURCE),
        ("run_sql_query", {"query": "select 1"}, SOURCE),
    ]


def test_the_orchestrator_no_longer_calls_a_tool_or_duckdb_directly():
    source = inspect.getsource(graph)
    assert ".fn(" not in source and "import duckdb" not in source
    assert "strategy.run(" in source


def test_a_default_question_does_not_load_pyspark():
    """Run apart from the suite: other libraries imported by it may load pyspark themselves."""
    import subprocess
    import sys

    code = (
        "import sys; from backend.engines import strategy; "
        "c = strategy.pick('run_sql_query', {'dataset_id': 'x'}); "
        "assert c.label == 'duckdb' and c.reason; assert 'pyspark' not in sys.modules"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_asking_for_spark_without_it_refuses_with_the_reason(monkeypatch):
    from backend.engines import spark_status

    monkeypatch.setattr(spark_status, "status", lambda: {"state": "missing", "reason": "no java"})
    with pytest.raises(ExecutionError, match="no java"):
        strategy.pick("run_sql_query", SOURCE, prefer="spark")


def test_asking_for_spark_on_a_tool_it_lacks_keeps_the_default_and_says_so():
    choice = strategy.pick("describe_dataset", SOURCE, prefer="spark")
    assert choice.label == "pandas" and "Spark does not run" in choice.reason


def test_a_failed_run_still_says_which_engine_tried(monkeypatch):
    class Breaks:
        label = "spark-local"

        def execute_sql(self, query, dataset):
            raise ExecutionError("Spark stopped the query after 60 seconds.")

    choice = strategy.Choice(Breaks(), "execute_sql", "the file is big")
    monkeypatch.setattr(strategy, "pick", lambda *a: choice)
    with pytest.raises(ExecutionError) as caught:
        strategy.run("run_sql_query", {"query": "SELECT 1"}, {}, "auto")
    assert caught.value.choice is choice


def test_the_answer_to_a_failed_query_names_the_engine_that_tried(monkeypatch):
    class Slow:
        label = "spark-local"

    error = ExecutionError("Spark stopped the query after 60 seconds.")
    error.choice = strategy.Choice(Slow(), "execute_sql", "the file is big")

    def fails(*args):
        raise error

    monkeypatch.setattr(graph.strategy, "run", fails)
    state = {"current_plan": {"tool": "run_sql_query", "arguments": {"query": "x"}}, "source": {}}
    got = graph.execute_node(state)["execution_results"]
    assert got["engine"] == {"name": "spark-local", "reason": "the file is big"}
    assert "Spark (local)" in graph.method_citation("x", False, {}, got["engine"]["name"])


def test_the_same_query_on_an_unchanged_file_is_not_run_twice(tmp_path, monkeypatch):
    from backend.data import registry

    path = tmp_path / "a.csv"
    path.write_text("x\n1\n2\n")
    monkeypatch.setattr(registry, "get", lambda _id: {"path": str(path)})
    runs = []

    class Counts:
        label = "duckdb"

        def execute_sql(self, query, dataset):
            runs.append(query)
            return {"rows": [[len(runs)]]}

    choice = strategy.Choice(Counts(), "execute_sql", "test")
    monkeypatch.setattr(strategy, "pick", lambda *a: choice)
    ask = {"query": "SELECT  COUNT(*)  FROM data"}
    first, _ = strategy.run("run_sql_query", ask, {"dataset_id": "x"})
    again, said = strategy.run(
        "run_sql_query", {"query": "SELECT COUNT(*) FROM data"}, {"dataset_id": "x"}
    )
    assert again == first and len(runs) == 1 and "kept" in said.reason  # spacing does not matter
    path.write_text("x\n1\n2\n3\n")  # the file changed: run again
    changed, _ = strategy.run("run_sql_query", ask, {"dataset_id": "x"})
    assert len(runs) == 2 and changed != first
    strategy.run("run_sql_query", {"query": "SELECT random()"}, {"dataset_id": "x"})
    strategy.run("run_sql_query", {"query": "SELECT random()"}, {"dataset_id": "x"})
    assert len(runs) == 4  # never kept


def test_an_analysis_is_kept_per_tool_and_arguments(tmp_path, monkeypatch):
    from backend.data import registry

    path = tmp_path / "a.csv"
    path.write_text("x\n1\n2\n")
    monkeypatch.setattr(registry, "get", lambda _id: {"path": str(path)})
    runs = []

    class Counts:
        label = "pandas"

        def profile(self, dataset, options):
            runs.append(options)
            return {"n": len(runs)}

    monkeypatch.setattr(strategy, "pick", lambda *a: strategy.Choice(Counts(), "profile", "test"))
    source = {"dataset_id": "x"}
    first, _ = strategy.run("analyse_distribution", {"column": "x"}, source)
    again, said = strategy.run("analyse_distribution", {"column": "x"}, source)
    assert again == first and len(runs) == 1 and "kept" in said.reason
    strategy.run("analyse_distribution", {"column": "y"}, source)  # other arguments
    strategy.run("analyse_categorical", {"column": "x"}, source)  # another tool
    assert len(runs) == 3


def test_big_parquet_sql_reads_its_own_file_and_nothing_else(tmp_path):
    import pandas as pd

    from orchestration.tools.sql_tool import query_parquet_on_disk

    data = tmp_path / "data.parquet"
    pd.DataFrame({"a": [1, 2, 3]}).to_parquet(data)
    other = tmp_path / "secret.csv"
    other.write_text("x\n42\n")

    assert query_parquet_on_disk("SELECT sum(a) AS s FROM data", str(data), 2**30)["rows"] == [[6]]
    for query in (
        f"SELECT * FROM read_csv('{other.as_posix()}')",
        f"SELECT * FROM read_text('{other.as_posix()}')",
        f"SELECT * FROM read_parquet('{other.with_name('x.parquet').as_posix()}')",
    ):
        with pytest.raises(Exception):
            query_parquet_on_disk(query, str(data), 2**30)
