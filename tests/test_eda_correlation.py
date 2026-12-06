from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backend.analytics.eda.correlation import compute_correlation, correlation_matrix
from backend.analytics.validation.verifier import verify_correlation, verify_matrix
from backend.data.schema import typed, typed_table
from tests.fixtures.known_values import known_pearson, known_skewed

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"


def test_normal_data_uses_pearson():
    result = compute_correlation(known_pearson(), "x", "y")

    assert result["method"] == "pearson" and result["r"] == pytest.approx(0.75)
    assert result["n"] == 200
    assert {t["test"] for t in result["normality"].values()} == {"shapiro"}
    assert verify_correlation(known_pearson(), result)["status"] == "pass"


def test_skewed_data_uses_spearman():
    result = compute_correlation(known_skewed(), "x", "y")

    assert result["method"] == "spearman" and result["r"] == pytest.approx(1.0)
    assert result["normality"]["y"]["normal"] is False
    assert verify_correlation(known_skewed(), result)["status"] == "pass"


def test_large_columns_use_dagostino_and_ties_and_nulls_agree():
    rng = np.random.default_rng(1)
    x = rng.integers(0, 20, 6000).astype(float)
    y = x + rng.integers(0, 5, 6000)
    x[::7] = np.nan
    frame = pd.DataFrame({"x": x, "y": y})

    result = compute_correlation(frame, "x", "y")

    assert result["normality"]["x"]["test"] == "dagostino"
    assert result["n"] == int(frame.dropna().shape[0])
    assert result["r"] == pytest.approx(frame["x"].corr(frame["y"], method="spearman"))
    assert verify_correlation(frame, result)["status"] == "pass"


def test_constant_column_has_no_r():
    frame = pd.DataFrame({"x": [1.0, 1, 1, 1], "y": [1.0, 2, 3, 4]})
    result = compute_correlation(frame, "x", "y")
    assert result["r"] is None and result["normality"]["x"]["normal"] is False
    assert verify_correlation(frame, result)["status"] == "pass"


@pytest.mark.parametrize(
    "x, y, message",
    [("x", "city", "not a numeric column"), ("x", "nope", "no column named")],
)
def test_bad_columns_are_refused(x, y, message):
    frame = typed(pd.DataFrame({"x": [1, 2, 3], "city": ["a", "b", "c"]}))
    with pytest.raises(ValueError, match=message):
        compute_correlation(frame, x, y)


def test_too_few_pairs_are_refused():
    frame = pd.DataFrame({"x": [1.0, 2, np.nan], "y": [1.0, 2, 3]})
    with pytest.raises(ValueError, match="at least 3"):
        compute_correlation(frame, "x", "y")


def test_matrix_on_the_demo_matches_pandas():
    frame = typed_table(CSV)

    result = correlation_matrix(frame)

    assert result["method"] == "spearman"  # one method for the whole table
    columns = ["units_sold", "unit_price", "revenue", "discount_pct"]
    assert result["columns"] == columns
    expected = frame[columns].astype(float).corr(method="spearman").to_numpy()
    assert np.array(result["matrix"]) == pytest.approx(expected, rel=1e-9)
    assert all(-1 <= v <= 1 for row in result["matrix"] for v in row)
    strengths = [abs(p["r"]) for p in result["pairs"]]
    assert len(strengths) == 6 and strengths == sorted(strengths, reverse=True)
    assert verify_matrix(frame, result)["status"] == "pass"


def test_matrix_is_pearson_only_when_every_column_is_normal():
    assert correlation_matrix(known_pearson())["method"] == "pearson"
    frame = known_pearson().assign(z=known_skewed()["y"])
    assert correlation_matrix(frame)["method"] == "spearman"


def test_verifiers_catch_a_wrong_r():
    pair = compute_correlation(known_pearson(), "x", "y")
    pair["r"] += 0.001
    assert verify_correlation(known_pearson(), pair)["status"] == "fail"
    matrix = correlation_matrix(known_pearson())
    matrix["matrix"][0][1] += 0.001
    verdict = verify_matrix(known_pearson(), matrix)
    assert [d["value"] for d in verdict["discrepancies"]] == ["x~y.matrix"]
