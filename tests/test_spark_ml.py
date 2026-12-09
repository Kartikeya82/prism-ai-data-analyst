"""Stage 2 Week 6: classification on Spark MLlib, checked against scikit-learn, and rendered as an answer."""

import numpy as np
import pandas as pd
import pytest

from backend.engines import spark_engine, spark_status, strategy
from backend.execution.sandbox import ExecutionError
from orchestration.response import findings, views

pytestmark = pytest.mark.spark
if not spark_status.available():
    pytest.skip(spark_status.status()["reason"], allow_module_level=True)

SCHEMA = {
    "columns": [
        {"name": "x", "type": "numeric"},
        {"name": "z", "type": "numeric"},
        {"name": "g", "type": "categorical"},
        {"name": "churn", "type": "categorical"},
        {"name": "spend", "type": "numeric"},
    ]
}


@pytest.fixture(scope="module")
def table(tmp_path_factory):
    rng = np.random.default_rng(1)
    n = 4000
    x, g = rng.normal(size=n), rng.choice(["a", "b", "c"], n)
    frame = pd.DataFrame(
        {
            "x": x,
            "z": rng.normal(size=n),
            "g": g,
            "churn": np.where(x + (g == "a") * 0.8 + rng.normal(0, 0.7, n) > 0.3, "yes", "no"),
            "spend": rng.normal(100, 20, n),
        }
    )
    path = tmp_path_factory.mktemp("ml") / "t.parquet"
    frame.to_parquet(path)
    return path


@pytest.fixture(autouse=True)
def registered(table, monkeypatch):
    record = {"path": str(table), "schema": SCHEMA}
    monkeypatch.setattr(spark_engine.registry, "get", lambda _id: record)


def _train(**options):
    config = {"tool": "train_classifier", "target": "churn", "model": "Random forest", **options}
    return spark_engine.SparkEngine().train_model({"dataset_id": "x"}, config)


@pytest.fixture(scope="module")
def trained(table):
    record = {"path": str(table), "schema": SCHEMA}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(spark_engine.registry, "get", lambda _id: record)
        return _train()


def test_spark_trains_a_classifier_and_the_checks_pass(trained):
    assert trained["classes"] == ["no", "yes"] and trained["problem"] == "binary"
    assert trained["best"] == "Random forest" and len(trained["models"][0]["fold_scores"]) == 5
    assert trained["evaluation"]["accuracy"] > trained["baseline"] + 0.1
    assert trained["validation"]["status"] == "pass", trained["validation"]["discrepancies"]
    assert "holdout_accuracy_vs_scikit-learn" in trained["validation"]["checked_values"]
    assert trained["charts"][0]["validation"]["status"] == "pass"


def test_spark_and_scikit_learn_agree_within_three_points(trained, table):
    from backend.analytics.ml import comparator, trainer

    frame = pd.read_parquet(table)
    prepared = comparator.prepare(
        frame, "churn", trained["predictors"], frozenset(), "classification"
    )
    X_train, X_test, y_train, y_test = trainer.holdout(prepared["X"], prepared["y"], "binary")
    model = trainer.make("Random forest", "binary").fit(X_train, y_train)
    assert (
        abs(trained["evaluation"]["accuracy"] - float((model.predict(X_test) == y_test).mean()))
        <= 0.03
    )


def test_the_answer_is_written_like_any_other_model_answer(trained):
    shown = views.tables("train_classifier", trained)
    assert shown and "Random forest" in findings.finding("train_classifier", trained)
    assert "5-fold" in views.citation("train_classifier", trained, {"dataset_id": "x"})


def test_a_model_spark_lacks_runs_on_pandas_and_says_so():
    with pytest.raises(ExecutionError, match="XGBoost"):
        _train(model="XGBoost")


def test_a_number_cannot_be_classified_on_spark():
    with pytest.raises(ExecutionError, match="classifiers"):
        _train(target="spend", task="regression")


def test_spark_claims_train_classifier_and_nothing_else_for_models():
    choice = strategy.pick("train_classifier", {"dataset_id": "x"}, prefer="spark")
    assert choice.label == "spark-local" and choice.operation == "train_model"
    assert strategy.pick("compare_models", {"dataset_id": "x"}, prefer="spark").label == "pandas"
