"""Normality tests and cluster assignments are computed a second way and compared."""

import numpy as np
import pandas as pd
import pytest

from backend.analytics.eda.correlation import compute_correlation, correlation_matrix
from backend.analytics.eda.distribution import analyse_distribution, normality
from backend.analytics.validation import verifier
from tests.test_clustering import run as run_clustering

RNG = np.random.default_rng(7)


@pytest.mark.parametrize("n", [3, 4, 5, 6, 11, 12, 80, 4999, 5000, 20000])
@pytest.mark.parametrize("shape", ["normal", "exponential", "tied"])
def test_the_second_calculation_agrees(n, shape):
    values = {
        "normal": lambda: RNG.normal(1e6, 3, n),
        "exponential": lambda: RNG.exponential(2, n),
        "tied": lambda: RNG.integers(0, 5, n).astype(float),
    }[shape]()
    verdict = verifier._verdict(verifier._normality_checks("x", values, normality(values)))
    assert verdict["status"] == "pass", verdict["discrepancies"]


def test_no_spread_agrees_that_there_is_no_test():
    values = np.ones(10)
    assert verifier._verdict(verifier._normality_checks("x", values, normality(values)))[
        "status"
    ] == ("pass")


@pytest.mark.parametrize("n", [100, 6000])
@pytest.mark.parametrize("field", ["statistic", "p_value", "normal", "test"])
def test_a_tampered_value_is_reported(n, field):
    values = RNG.normal(0, 1, n)
    found = dict(normality(values))
    found[field] = {
        "statistic": lambda v: v * 1.001,
        "p_value": lambda v: v + 0.001,
        "normal": lambda v: not v,
        "test": lambda v: "other",
    }[field](found[field])
    verdict = verifier._verdict(verifier._normality_checks("x", values, found))
    assert [d["value"] for d in verdict["discrepancies"]] == [f"x.normality.{field}"]


def frame():
    return pd.DataFrame({"a": RNG.normal(0, 1, 200), "b": RNG.exponential(1, 200)})


@pytest.mark.parametrize(
    "run, verify, where",
    [
        (lambda f: analyse_distribution(f, "a"), verifier.verify_distribution, ["normality"]),
        (
            lambda f: compute_correlation(f, "a", "b"),
            verifier.verify_correlation,
            ["normality", "b"],
        ),
        (correlation_matrix, verifier.verify_matrix, ["normality", "a"]),
    ],
)
def test_each_tool_has_its_normality_tests_checked(run, verify, where):
    data = frame()
    output = run(data)
    assert verify(data, output)["status"] == "pass"
    found = output
    for key in where:
        found = found[key]
    found["statistic"] *= 1.01
    assert verify(data, output)["status"] == "fail"


def test_a_row_in_the_wrong_cluster_is_reported(monkeypatch):
    from sklearn.cluster import KMeans

    data = pd.DataFrame(
        {"a": np.r_[RNG.normal(0, 1, 60), RNG.normal(9, 1, 60)], "b": RNG.normal(0, 1, 120)}
    )
    output = run_clustering(data)
    verdict, _ = verifier.verify_clustering(data, output)
    assert "rows_not_at_nearest_centre" in verdict["checked_values"]
    assert verdict["status"] == "pass"

    real = KMeans.fit

    def moved(self, X, *args, **kwargs):
        real(self, X, *args, **kwargs)
        self.labels_ = self.labels_.copy()
        self.labels_[0] = (self.labels_[0] + 1) % self.n_clusters
        return self

    monkeypatch.setattr(KMeans, "fit", moved)
    verdict, _ = verifier.verify_clustering(data, output)
    assert "rows_not_at_nearest_centre" in [d["value"] for d in verdict["discrepancies"]]
