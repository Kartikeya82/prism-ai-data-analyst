import math

import numpy as np
import pandas as pd

from tests.test_transforms import route, run, table, transforms, verdict


def test_date_parts_by_hand():
    frame = table(d=pd.to_datetime(["2024-01-06", "2024-01-08", None, "2023-12-31"]))
    steps, _, after, applied = run(frame, transforms.plan_features)
    assert [s["kind"] for s in steps] == ["datetime_parts"]
    first = after.iloc[0]
    # Saturday 6 January 2024
    assert [int(first[f"d_{p}"]) for p in transforms.PARTS] == [2024, 1, 6, 5, 1]
    assert [int(after.iloc[1][f"d_{p}"]) for p in transforms.PARTS] == [
        2024,
        1,
        8,
        0,
        0,
    ]  # a Monday
    assert [int(after.iloc[3][f"d_{p}"]) for p in transforms.PARTS] == [
        2023,
        12,
        31,
        6,
        1,
    ]  # a Sunday
    assert after["d_year"].isna().tolist() == [False, False, True, False]
    assert verdict(frame, applied, after)["status"] == "pass"


def test_log_by_hand_and_default_rule():
    e = math.e
    frame = table(x=[1.0, e, e**2], skewed=[1.0, 1.0, 1.0, 1.0, 50.0][:3], y=[1.0, 2.0, 3.0])
    steps, flagged, after, applied = run(frame, transforms.plan_features, ["x"])
    assert np.allclose(after["x_log"], [0, 1, 2])
    assert steps[0]["citation"] == "Added x_log, the natural log of x, as you asked."
    assert verdict(frame, applied, after)["status"] == "pass"


def test_skewed_positive_columns_get_a_log_by_default():
    frame = table(
        s=[1.0, 1.0, 1.0, 2.0, 1.0, 40.0],
        flat=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
        neg=[-1.0, 1.0, 1.0, 1.0, 1.0, 60.0],
    )
    steps, _ = transforms.plan_features(frame)
    assert [(s["kind"], s["column"]) for s in steps] == [("log", "s")]
    assert "right-skewed" in steps[0]["citation"]


def test_square_and_interaction_by_hand():
    frame = table(a=[1.0, 2.0], b=[3.0, 4.0])
    steps, _, after, applied = run(frame, transforms.plan_features, None, ["a"], ["a", "b"])
    assert after["a_squared"].tolist() == [1.0, 4.0]
    assert after["a_x_b"].tolist() == [3.0, 8.0]
    assert verdict(frame, applied, after)["status"] == "pass"


def test_a_wrong_log_table_is_caught():
    frame = table(x=[1.0, 2.0, 4.0])
    _, _, after, applied = run(frame, transforms.plan_features, ["x"])
    after.loc[0, "x_log"] = 9.0
    assert verdict(frame, applied, after)["status"] == "fail"


def test_feature_phrases_route():
    schema = {"columns": [{"name": "a", "type": "numeric"}, {"name": "b", "type": "numeric"}]}
    assert route("create features", schema) == ("create_features", {})
    assert route("log transform a", schema) == ("create_features", {"log": ["a"]})
    assert route("polynomial features of a", schema) == ("create_features", {"polynomial": ["a"]})
    assert route("interaction between a and b", schema) == (
        "create_features",
        {"interaction": ["a", "b"]},
    )
