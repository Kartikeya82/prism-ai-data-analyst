"""Every answered question is recorded as an MLflow run, in a local store, without ever
breaking the answer."""

import threading
import time

import pytest
from mlflow import MlflowClient

from orchestration import graph
from orchestration.tracking import mlflow_logger as logger

SCHEMA = {
    "row_count": 100,
    "columns": [
        {"name": "price", "null_count": 10},
        {"name": "units", "null_count": 0},
    ],
}
FIGURE = {"data": [{"type": "bar", "x": [1], "y": [2]}], "layout": {}}


def final(
    tool="compute_correlation_matrix", output=None, by_model=False, planned_by="rule", charts=1
):
    return {
        "source": {"dataset_id": "abc123"},
        "question": "show the correlation matrix",
        "dataset_schema": SCHEMA,
        "current_plan": {"tool": tool, "arguments": {}, "planned_by": planned_by},
        "execution_results": {
            "output": (
                output
                if output is not None
                else {
                    "method": "spearman",
                    "pairs": [
                        {"x": "price", "y": "units", "r": -0.5, "n": 90},
                        {"x": "price", "y": "cost", "r": None, "n": 0},
                    ],
                }
            )
        },
        "response": {
            "tool": tool,
            "finding": "Price falls as units rise.",
            "finding_by_model": by_model,
            "method_citation": "Spearman",
            "code": "df.corr()",
            "validation": "pass",
            "validation_note": "",
            "result": {"row_count": 1},
            "charts": [{"kind": "heatmap", "title": "t", "figure": FIGURE}] * charts,
        },
    }


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(logger, "_export", lambda figure: b"\x89PNG fake")
    return tmp_path / "mlflow"


def read(store, run_id):
    client = MlflowClient(tracking_uri=logger.uri(store))
    return client, client.get_run(run_id)


def test_a_run_has_parameters_metrics_tags_and_a_plot(store, monkeypatch):
    monkeypatch.setattr(logger, "provider_for", lambda tier: ("a-model", "", ""))
    client, run = read(store, logger.record(final(), store))
    assert run.data.params == {
        "dataset_id": "abc123",
        "query": "show the correlation matrix",
        "llm_tier": "none",
        "engine": "pandas",
    }
    assert run.data.metrics["row_count"] == 100
    assert run.data.metrics["null_pct"] == 5.0  # 10 gaps in 200 cells
    assert run.data.metrics["result_rows"] == 1
    assert run.data.metrics["r_price__units"] == -0.5
    assert "r_price__cost" not in run.data.metrics  # no spread, no coefficient
    assert run.data.tags["prism.method"] == "spearman"
    assert run.info.run_name == "show the correlation matrix"
    assert run.data.tags["prism.validation"] == "pass"
    assert run.data.tags["prism.plot_format"] == "png"
    names = {a.path for a in client.list_artifacts(run.info.run_id, "plots")}
    assert names == {"plots/1_heatmap.png"}
    assert {a.path for a in client.list_artifacts(run.info.run_id)} >= {"answer.json"}


def test_the_tiers_that_really_ran_are_recorded(store, monkeypatch):
    monkeypatch.setattr(logger, "provider_for", lambda tier: (f"{tier}-model", "", ""))
    _, run = read(store, logger.record(final(by_model=True, planned_by="model"), store))
    assert run.data.params["llm_tier"] == "tier2:light-model, tier3:reasoning-model"


def test_a_sql_answer_is_tagged_and_skips_correlations(store):
    done = final(tool="run_sql_query", output={}, charts=0)
    done["source"] = {"database": "C:/x/shop.db", "table": "orders"}
    _, run = read(store, logger.record(done, store))
    assert run.data.tags["prism.method"] == "duckdb_sql"
    assert run.data.params["dataset_id"] == "shop.db:orders"
    assert run.data.tags["prism.plot_format"] == "none"
    assert not [m for m in run.data.metrics if m.startswith("r_")]


def test_only_the_strongest_correlations_are_kept():
    pairs = [{"x": f"a{i}", "y": "b", "r": i / 100} for i in range(1, 40)]
    kept = logger._correlations({"pairs": pairs})
    assert len(kept) == logger.MAX_CORRELATIONS and "r_a39__b" in kept and "r_a1__b" not in kept


def test_a_full_eda_correlations_are_read():
    kept = logger._correlations({"correlation": {"pairs": [{"x": "a", "y": "b", "r": 0.3}]}})
    assert kept == {"r_a__b": 0.3}


def test_without_a_browser_the_plot_is_kept_as_json_and_says_so(store, monkeypatch):
    def broken(figure):
        raise RuntimeError("Chrome not found")

    monkeypatch.setattr(logger, "_export", broken)
    client, run = read(store, logger.record(final(), store))
    assert run.data.tags["prism.plot_format"] == "plotly_json"
    assert "Chrome not found" in run.data.tags["prism.export_warning"]
    assert {a.path for a in client.list_artifacts(run.info.run_id, "plots")} == {
        "plots/1_heatmap.json"
    }


def test_a_full_eda_logs_the_charts_from_its_sections_up_to_a_limit(store):
    done = final(tool="run_full_eda", charts=0)
    chart = {"kind": "histogram", "title": "t", "figure": FIGURE}
    done["response"]["sections"] = [
        {"charts": [chart] * 4},
        {"charts": []},
        {"charts": [chart] * 5},
    ]
    client, run = read(store, logger.record(done, store))
    assert len(client.list_artifacts(run.info.run_id, "plots")) == logger.MAX_PLOTS
    assert run.data.tags["prism.plots_skipped"] == "3"
    assert run.data.tags["prism.plot_format"] == "png"


def test_a_logging_failure_is_swallowed_and_logged(monkeypatch, caplog):
    def broken(done):
        raise RuntimeError("disk full")

    monkeypatch.setattr(logger, "record", broken)
    logger._safely(final())  # does not raise
    assert "MLflow logging failed" in caplog.text


def test_run_returns_the_answer_even_if_tracking_breaks(monkeypatch):
    class Graph:
        def invoke(self, state):
            return final()

    def broken(done):
        raise RuntimeError("no")

    monkeypatch.setattr(graph, "GRAPH", Graph())
    monkeypatch.setattr(logger, "ENABLED", True)
    monkeypatch.setattr(logger, "_safely", broken)  # the worker thread raises, the answer does not
    assert graph.run({})["tool"] == "compute_correlation_matrix"
    logger._worker.shutdown(wait=True)


def test_an_export_that_never_returns_does_not_stop_the_run(tmp_path, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr("plotly.io.to_image", lambda *args, **kwargs: release.wait(30))
    monkeypatch.setattr(logger, "EXPORT_TIMEOUT", 0.2)
    started = time.monotonic()
    try:
        client, run = read(tmp_path, logger.record(final(), tmp_path))
    finally:
        release.set()
    assert time.monotonic() - started < 20
    assert run.info.status == "FINISHED"
    assert run.data.tags["prism.plot_format"] == "plotly_json"
    assert "did not finish" in run.data.tags["prism.export_warning"]
