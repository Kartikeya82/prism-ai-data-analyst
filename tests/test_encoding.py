import pandas as pd

from tests.test_transforms import route, run, table, transforms, verdict


def test_one_hot_columns_by_hand():
    frame = table(city=["Paris", "Rome", "Paris", "Berlin"], n=[1.0, 2.0, 3.0, 4.0])
    steps, flagged, after, applied = run(frame, transforms.plan_encode)
    assert [(s["kind"], s["column"], s["default_on"]) for s in steps] == [("one_hot", "city", True)]
    assert list(after.columns) == ["city_Berlin", "city_Paris", "city_Rome", "n"]
    assert after["city_Berlin"].tolist() == [0, 0, 0, 1]
    assert after["city_Paris"].tolist() == [1, 0, 1, 0]
    assert after["city_Rome"].tolist() == [0, 1, 0, 0]
    assert steps[0]["citation"] == (
        "One-hot encoded city into 3 columns (city_Berlin, city_Paris, city_Rome), "
        "because it has 3 distinct values (10 or fewer)."
    )
    assert verdict(frame, applied, after)["status"] == "pass"


def test_ten_values_one_hot_eleven_label():
    ten = table(c=list("abcdefghij") * 2)
    eleven = table(c=list("abcdefghijk") * 2)
    assert transforms.plan_encode(ten)[0][0]["kind"] == "one_hot"
    steps, _, after, applied = run(eleven, transforms.plan_encode)
    assert steps[0]["kind"] == "label"
    assert sorted(after["c"].unique()) == list(range(11))
    assert applied[0]["parameters"]["map"]["a"] == 0 and applied[0]["parameters"]["map"]["k"] == 10
    assert verdict(eleven, applied, after)["status"] == "pass"


def test_phrases_override_the_method():
    frame = table(city=["a", "b", "a", "b"])
    steps, _, after, _ = run(frame, transforms.plan_encode, "city", "label")
    assert steps[0]["kind"] == "label" and "as you asked" in steps[0]["citation"]
    assert after["city"].tolist() == [0, 1, 0, 1]


def test_gaps_one_value_and_identifiers_are_handled():
    frame = table(
        gap=["a", None, "b", "a"],
        same=["x"] * 4,
        who=["p", "q", "r", "s"],
        flag=["u", "v", "u", "v"],
    )
    steps, flagged = transforms.plan_encode(frame)
    assert {s["column"]: s["default_on"] for s in steps} == {"who": False, "flag": True}
    assert any(f.startswith("gap:") and "clean" in f for f in flagged)
    assert any(f.startswith("same:") for f in flagged)


def test_a_wrong_code_is_caught():
    frame = table(c=list("abcdefghijk") * 2)
    steps, _, after, applied = run(frame, transforms.plan_encode)
    applied[0]["parameters"]["map"]["a"] = 5
    assert verdict(frame, applied, after)["status"] == "fail"


def test_a_wrong_table_is_caught():
    frame = table(city=["Paris", "Rome", "Paris", "Berlin"])
    _, _, after, applied = run(frame, transforms.plan_encode)
    after.loc[0, "city_Paris"] = 0
    assert "transformed_table" in [
        d["value"] for d in verdict(frame, applied, after)["discrepancies"]
    ]


def test_names_that_clash_are_skipped():
    frame = table(city=["a", "b", "a", "b"], city_a=[1.0, 2.0, 3.0, 4.0])
    steps, flagged = transforms.plan_encode(frame)
    assert steps == [] and "exists already" in flagged[0]


def test_encode_phrases_route():
    schema = {
        "columns": [{"name": "city", "type": "categorical"}, {"name": "n", "type": "numeric"}]
    }
    assert route("encode the categorical columns", schema) == ("encode_categorical", {})
    assert route("label encode city", schema) == (
        "encode_categorical",
        {"column": "city", "method": "label"},
    )
    assert route("one-hot encode n", schema) is None
