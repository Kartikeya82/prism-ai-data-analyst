"""Correctness targets for the Phase 2 EDA engine, written before the engine.

The Week 7 function names and return shapes are provisional until their interface is designed.
"""

import pytest

from tests.fixtures.known_values import known_distribution, known_means, known_pearson

PHASE_2 = pytest.mark.xfail(strict=True, reason="EDA engine is built in Phase 2")


def test_fixture_means():
    assert known_means().mean().to_dict() == {"a": 3.0, "b": 25.0}


def test_fixture_pearson():
    df = known_pearson()
    assert df["x"].corr(df["y"]) == pytest.approx(0.75)


def test_fixture_distribution():
    shares = known_distribution()["label"].value_counts(normalize=True).to_dict()
    assert shares == pytest.approx({"a": 0.5, "b": 0.3, "c": 0.2})


def test_describe_dataset_means():
    from backend.analytics.eda.describe import describe_dataset

    columns = describe_dataset(known_means())["columns"]
    assert columns["a"]["mean"] == pytest.approx(3.0)
    assert columns["b"]["mean"] == pytest.approx(25.0)


@PHASE_2
def test_compute_correlation_pearson():
    from backend.analytics.eda.correlation import compute_correlation

    result = compute_correlation(known_pearson(), "x", "y")
    assert result["method"] == "pearson"
    assert result["r"] == pytest.approx(0.75)


@PHASE_2
def test_analyse_categorical_distribution():
    from backend.analytics.eda.categorical import analyse_categorical

    result = analyse_categorical(known_distribution(), "label")
    assert result["percentages"] == pytest.approx({"a": 50.0, "b": 30.0, "c": 20.0})
