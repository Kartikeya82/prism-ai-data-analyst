import pandas as pd
import pytest

from backend.analytics.eda.categorical import analyse_categorical
from backend.analytics.validation.verifier import verify_categorical
from backend.data.schema import typed
from tests.fixtures.known_values import known_distribution


def test_known_shares():
    result = analyse_categorical(known_distribution(), "label")

    assert [(v["value"], v["count"], v["percent"]) for v in result["values"]] == [
        ("a", 5, 50.0),
        ("b", 3, 30.0),
        ("c", 2, 20.0),
    ]
    assert (result["n"], result["cardinality"], result["other_count"]) == (10, 3, 0)
    assert verify_categorical(known_distribution(), result)["status"] == "pass"


def test_top_values_ties_and_nulls():
    frame = typed(pd.DataFrame({"c": ["b", "a", "c", "c", None]}))
    result = analyse_categorical(frame, "c", top_n=2)
    assert [v["value"] for v in result["values"]] == ["c", "a"]
    assert (result["n"], result["null_count"], result["other_count"]) == (4, 1, 1)
    assert result["values"][0]["percent"] == 50.0
    assert verify_categorical(frame, result)["status"] == "pass"


@pytest.mark.parametrize("distinct, flagged", [(50, False), (51, True)])
def test_high_cardinality(distinct, flagged):
    frame = typed(pd.DataFrame({"c": [f"v{i}" for i in range(distinct)]}))
    assert analyse_categorical(frame, "c")["high_cardinality"] is flagged


def test_numeric_column_is_refused():
    with pytest.raises(ValueError, match="not a categorical"):
        analyse_categorical(pd.DataFrame({"n": [1.5, 2.5]}), "n")


def test_verifier_catches_a_wrong_count():
    result = analyse_categorical(known_distribution(), "label")
    result["values"][1]["count"] = 4
    assert verify_categorical(known_distribution(), result)["status"] == "fail"
