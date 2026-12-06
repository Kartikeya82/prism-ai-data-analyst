from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backend.analytics.eda.distribution import analyse_distribution
from backend.analytics.validation.verifier import verify_distribution
from backend.data.schema import typed_table

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"


def test_revenue_matches_pandas():
    frame = typed_table(CSV)

    result = analyse_distribution(frame, "revenue")

    assert result["n"] == sum(result["counts"]) == 50000
    assert len(result["counts"]) == 30 and len(result["edges"]) == 31
    assert result["skewness"] == pytest.approx(frame["revenue"].skew())
    assert result["kurtosis"] == pytest.approx(frame["revenue"].kurt())
    assert result["normality"]["test"] == "dagostino"
    assert verify_distribution(frame, result)["status"] == "pass"


@pytest.mark.parametrize(
    "values, fit",
    [
        (np.random.default_rng(0).normal(10, 2, 800), "normal"),
        (np.random.default_rng(0).lognormal(0, 1, 800), "lognormal"),
        (np.random.default_rng(0).uniform(-3, 3, 800), "uniform"),
    ],
)
def test_suggested_fit(values, fit):
    frame = pd.DataFrame({"x": values})
    result = analyse_distribution(frame, "x")
    assert result["fit"]["suggestion"] == fit
    assert (result["fit"]["ks"]["lognormal"] is None) == (values.min() <= 0)
    assert verify_distribution(frame, result)["status"] == "pass"


def test_constant_column():
    frame = pd.DataFrame({"x": [5.0] * 10})
    result = analyse_distribution(frame, "x")
    assert result["skewness"] is None and result["fit"]["suggestion"] is None
    assert verify_distribution(frame, result)["status"] == "pass"


def test_verifier_catches_a_wrong_count():
    frame = pd.DataFrame({"x": [1.0, 2, 2, 3, 9]})
    result = analyse_distribution(frame, "x")
    result["counts"][0] += 1
    assert verify_distribution(frame, result)["status"] == "fail"
