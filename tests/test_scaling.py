import math

import numpy as np

from tests.test_transforms import route, run, table, transforms, verdict


def test_standard_by_hand():
    frame = table(x=[1.0, 2.0, 3.0, 4.0, 5.0])
    steps, _, after, applied = run(frame, transforms.plan_scale)
    r = math.sqrt(2)
    assert applied[0]["parameters"] == {"mean": 3.0, "std": r}
    assert np.allclose(after["x"], [-2 / r, -1 / r, 0, 1 / r, 2 / r])
    assert steps[0]["citation"].startswith(
        "Standardised x with its mean (3) and standard deviation (1.41421, population)"
    )
    assert verdict(frame, applied, after)["status"] == "pass"


def test_minmax_by_hand():
    frame = table(x=[1.0, 2.0, 3.0, 4.0, 5.0])
    _, _, after, applied = run(frame, transforms.plan_scale, "minmax")
    assert after["x"].tolist() == [0, 0.25, 0.5, 0.75, 1.0]
    assert verdict(frame, applied, after)["status"] == "pass"


def test_skipped_and_switched_off_columns():
    frame = table(
        x=[1.0, 2.0, 3.0, 4.0],
        const=[7.0, 7.0, 7.0, 7.0],
        gap=[1.0, None, 3.0, 4.0],
        flag=[0, 1, 0, 1],
        order_id=[11, 12, 13, 14],
    )
    steps, flagged = transforms.plan_scale(frame)
    assert {s["column"]: s["default_on"] for s in steps} == {"x": True, "order_id": False}
    assert any(f.startswith("const:") for f in flagged) and any(
        f.startswith("gap:") for f in flagged
    )


def test_label_codes_from_an_earlier_version_are_switched_off():
    frame = table(code=[0, 1, 2, 3], x=[1.0, 2.0, 4.0, 8.0])
    steps, _ = transforms.plan_scale(frame, "standard", frozenset({"code"}))
    assert {s["column"]: s["default_on"] for s in steps} == {"code": False, "x": True}


def test_a_wrong_mean_is_caught():
    frame = table(x=[1.0, 2.0, 3.0, 4.0, 5.0])
    _, _, after, applied = run(frame, transforms.plan_scale)
    applied[0]["parameters"]["mean"] = 3.5
    assert "x.mean" in [d["value"] for d in verdict(frame, applied, after)["discrepancies"]]


def test_scale_phrases_route():
    schema = {"columns": []}
    assert route("scale the numeric columns", schema) == ("scale_numeric", {"method": "standard"})
    assert route("normalise the numeric columns", schema) == ("scale_numeric", {"method": "minmax"})
    assert route("scale the numeric columns with min-max", schema) == (
        "scale_numeric",
        {"method": "minmax"},
    )
