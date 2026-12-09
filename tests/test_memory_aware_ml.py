"""Plan v4, Stage 1, Week 3: memory-aware training, sampling and the learning curve."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.analytics.ml import learning_curve as lc
from backend.analytics.ml import memory, sampling, trainer
from backend.analytics.validation.curve_verifier import verify_learning_curve
from backend.data import schema
from backend.db import sqlite
from backend.main import app
from orchestration.tools import ml_tools

client = TestClient(app, base_url="http://localhost")
KINDS = {"x1": "numeric", "x2": "numeric", "grade": "categorical", "y": "categorical"}


def table(rows: int, seed: int = 0, shares=(0.70, 0.25, 0.05)) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    y = rng.choice(["low", "mid", "high"], rows, p=list(shares))
    shift = {"low": 0.0, "mid": 1.0, "high": 2.0}
    return pd.DataFrame(
        {
            "x1": [rng.normal(shift[v]) for v in y],
            "x2": rng.normal(size=rows),
            "grade": rng.choice(["a", "b", "c"], rows),
            "y": y,
        }
    )


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")
    return tmp_path


def test_quotas_keep_every_class_and_stay_within_the_cap():
    counts = {"a": 700_000, "b": 250_000, "c": 40, "d": 3}
    given = memory.quotas(counts)
    assert sum(given.values()) == trainer.MAX_ROWS
    assert given["d"] == 3 and given["c"] >= trainer.MIN_PER_CLASS
    assert given["a"] > given["b"] > given["c"]
    assert memory.quotas({"a": 50, "b": 30}) == {"a": 50, "b": 30}  # all of it fits


def test_the_budget_is_a_share_of_free_memory(monkeypatch):
    monkeypatch.setenv("PRISM_ML_MEMORY_SHARE", "0.25")
    quarter = memory.budget()
    monkeypatch.setenv("PRISM_ML_MEMORY_SHARE", "0.5")
    assert memory.budget() > quarter
    monkeypatch.setenv("PRISM_ML_MEMORY_SHARE", "not a number")
    assert memory.share() == memory.DEFAULT_SHARE


def test_the_estimate_counts_encoded_columns():
    kinds = {
        "n": "numeric",
        "t": "categorical",
        "long": "categorical",
        "d": "datetime",
        "y": "categorical",
    }
    width = memory.width(kinds, {"t": 4, "long": 90}, "y")
    assert width == 1 + 1 + 3  # target, the number, the text column less its first value
    assert memory.estimate(1000, width) == 1000 * width * memory.BYTES * memory.COPIES


def test_a_file_that_fits_is_loaded_as_always(tmp_path):
    path = tmp_path / "a.csv"
    table(500).to_csv(path, index=False)
    frame, info = sampling.load(
        {"path": str(path)}, "y", KINDS, lambda s: schema.typed_table(Path(s["path"]))
    )
    assert info["loaded"] == "full" and info["original_rows"] == 500 and len(frame) == 500


def test_a_sample_is_drawn_by_duckdb_without_pandas_reading_the_file(tmp_path, monkeypatch):
    path = tmp_path / "big.csv"
    source = table(30_000)
    source.to_csv(path, index=False)
    monkeypatch.setenv("PRISM_ML_MEMORY_SHARE", "1e-9")

    def refuse(*args, **kwargs):
        raise AssertionError("the whole file was read with pandas")

    monkeypatch.setattr(schema, "read_table", refuse)
    frame, info = sampling.load({"path": str(path)}, "y", KINDS, refuse)
    assert info["loaded"] == "sample" and info["original_rows"] == 30_000
    assert len(frame) == trainer.MAX_ROWS
    assert info["original_classes"] == source["y"].value_counts().to_dict()
    assert frame["y"].value_counts().min() >= trainer.MIN_PER_CLASS
    assert str(frame["x1"].dtype).startswith("float") and str(frame["grade"].dtype) == "string"
    again, _ = sampling.load({"path": str(path)}, "y", KINDS, refuse)
    assert frame.equals(again)  # a seed: the same sample every time


def test_a_number_target_is_a_random_sample(tmp_path, monkeypatch):
    path = tmp_path / "num.csv"
    frame = table(25_000)
    frame["amount"] = frame["x1"] * 3 + frame["x2"]
    frame.drop(columns="y").to_csv(path, index=False)
    monkeypatch.setenv("PRISM_ML_MEMORY_SHARE", "1e-9")
    kinds = {"x1": "numeric", "x2": "numeric", "grade": "categorical", "amount": "numeric"}
    sample, info = sampling.load({"path": str(path)}, "amount", kinds, lambda s: None)
    assert (
        info["loaded"] == "sample"
        and len(sample) == trainer.MAX_ROWS
        and "original_classes" not in info
    )


def test_a_curve_is_labelled_from_paired_folds():
    flat = {
        5000: [0.80, 0.81, 0.79, 0.80, 0.80],
        10000: [0.84, 0.85, 0.83, 0.84, 0.84],
        20000: [0.84, 0.85, 0.83, 0.84, 0.845],
    }
    assert lc.summarise("m", "binary", [5000, 10000, 20000], flat)["label"] == lc.SAME
    rising = {**flat, 20000: [0.90, 0.91, 0.89, 0.90, 0.905]}
    assert lc.summarise("m", "binary", [5000, 10000, 20000], rising)["label"] == lc.MORE
    noisy = {**flat, 20000: [0.80, 0.90, 0.84, 0.86, 0.82]}
    assert lc.summarise("m", "binary", [5000, 10000, 20000], noisy)["label"] == lc.UNSURE
    errors = {
        5000: [12.0] * 5,
        10000: [10.0, 10.1, 9.9, 10.0, 10.0],
        20000: [8.0, 8.1, 7.9, 8.0, 8.0],
    }
    assert (
        lc.summarise("m", "regression", [5000, 10000, 20000], errors)["label"] == lc.MORE
    )  # lower RMSE


def test_a_small_sample_gets_no_curve():
    X = pd.DataFrame({"a": np.arange(300.0)})
    found = lc.curve("Logistic regression", "binary", X, (np.arange(300) % 2))
    assert (
        found["points"] == []
        and found["label"] == lc.UNSURE
        and "at least 10,000" in found["reason"]
    )


def test_a_curve_is_checked_by_a_second_computation():
    frame = table(12_000, seed=4)
    y = (frame["y"] == "low").astype(int).to_numpy()
    X = frame[["x1", "x2"]]
    found = lc.curve("Logistic regression", "binary", X, y)
    assert [p["sample_size"] for p in found["points"]] == [5_000, 10_000, 12_000]
    assert found["label"] in lc.LABELS
    verdict = verify_learning_curve(X, y, "binary", found)
    assert verdict["status"] == "pass" and verdict["discrepancies"] == []
    found["points"][1]["mean"] += 0.01
    assert verify_learning_curve(X, y, "binary", found)["status"] == "fail"


def test_a_classifier_on_a_file_too_large_for_memory_trains_on_a_stratified_sample(
    store, monkeypatch
):
    """The 'done when' of Stage 1: a file too large for the memory allowed, a stratified sample, a
    labelled learning curve, and nothing called sufficient."""
    source = table(60_000, seed=7)
    made = client.post(
        "/datasets/upload",
        files={"file": ("big.csv", source.to_csv(index=False).encode(), "text/csv")},
    )
    dataset_id = made.json()["dataset_id"]
    monkeypatch.setenv("PRISM_ML_MEMORY_SHARE", "1e-9")  # inherited by the sandbox process
    out = ml_tools.train_classifier(
        {"dataset_id": dataset_id, "target": "y", "model": "Logistic regression"}
    )
    memory_note = out["memory"]
    assert memory_note["loaded"] == "sample"
    assert memory_note["original_rows"] == 60_000 and memory_note["sample_size"] == 20_000
    assert memory_note["estimate_mb"] > memory_note["budget_mb"]
    original, used = memory_note["class_counts"]["original"], memory_note["class_counts"]["sample"]
    assert original == source["y"].value_counts().to_dict()
    assert sum(used.values()) == 20_000
    for name, rows in used.items():  # proportional, give or take the floor kept for each class
        assert abs(rows - 20_000 * original[name] / 60_000) <= trainer.MIN_PER_CLASS
    found = out["learning_curve"]
    assert [p["sample_size"] for p in found["points"]] == [5_000, 10_000, 20_000]
    assert found["label"] in lc.LABELS and found["reason"] is None
    assert out["validation"]["status"] == "pass"
    assert "sufficient" not in json.dumps(out).lower()


def test_a_series_in_a_file_too_big_for_memory_uses_the_most_recent_rows(store, monkeypatch):
    from orchestration.tools import time_series as series

    days = pd.date_range("2023-01-01", periods=1000, freq="D")
    rng = np.random.default_rng(2)
    frame = pd.DataFrame(
        {
            "day": days.strftime("%Y-%m-%d"),
            "sales": 100 + np.arange(1000) * 0.1 + rng.normal(0, 3, 1000),
        }
    )
    made = client.post(
        "/datasets/upload",
        files={"file": ("s.csv", frame.to_csv(index=False).encode(), "text/csv")},
    )
    dataset_id = made.json()["dataset_id"]
    full = series.forecast_values(
        {"dataset_id": dataset_id, "date_col": "day", "value_col": "sales"}
    )
    assert "loaded" not in full["series"]
    # about 400 rows fit: a share of the free memory sized to that many rows of two columns
    share = 400 * 2 * memory.BYTES * memory.COPIES / memory.budget() * memory.share()
    monkeypatch.setenv("PRISM_ML_MEMORY_SHARE", repr(share))
    cut = series.forecast_values(
        {"dataset_id": dataset_id, "date_col": "day", "value_col": "sales"}
    )
    loaded = cut["series"]["loaded"]
    assert loaded["loaded"] == "recent" and loaded["original_rows"] == 1000
    assert 300 < loaded["rows_read"] < 410
    assert cut["series"]["n_periods"] < full["series"]["n_periods"]
    assert cut["validation"]["status"] == "pass" and cut["forecast"]


def test_a_curve_whose_folds_all_gained_the_same_is_still_checked():
    same = {5000: [0.7] * 5, 10000: [0.7] * 5, 20000: [0.7] * 5}
    found = lc.summarise("m", "binary", [5000, 10000, 20000], same)
    assert (
        found["label"] == lc.SAME and found["compared"]["low"] == found["compared"]["high"] == 0.0
    )
    X = pd.DataFrame({"a": np.arange(30_000.0)})
    y = np.zeros(30_000, dtype=int)
    y[::7] = 1  # nothing in "a" predicts it: every model says the majority class
    real = lc.curve("Logistic regression", "binary", X.iloc[:12_000], y[:12_000])
    verdict = verify_learning_curve(X.iloc[:12_000], y[:12_000], "binary", real)
    assert verdict["status"] == "pass", verdict["discrepancies"]
