"""Week 12: hypothesis tests on tables whose answers are worked out by hand or by scipy."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from scipy import stats

from backend.analytics.stats.hypothesis import run_hypothesis_test as run
from backend.analytics.validation import verifier
from backend.db import sqlite
from backend.main import app
from orchestration.routing import route

client = TestClient(app, base_url="http://localhost")


def two(a, b):
    return pd.DataFrame({"v": [*a, *b], "g": ["a"] * len(a) + ["b"] * len(b)})


def checked(frame, output):
    return verifier.verify_hypothesis(frame, output)


def test_student_t_by_hand():
    frame = two([1, 2, 3, 4, 5], [3, 4, 5, 6, 7])
    out = run(frame, "v", "g")
    assert out["test"] == "student" and out["df"] == 8
    assert out["statistic"] == pytest.approx(-2.0)
    assert out["p_value"] == pytest.approx(0.0805, abs=1e-4)
    assert out["effect_size"]["value"] == pytest.approx(-1.2649, abs=1e-4)
    assert out["effect_size"]["magnitude"] == "large" and out["n_total"] == 10
    assert not out["significant"]
    assert checked(frame, out)["status"] == "pass"


def test_chi_squared_by_hand():
    frame = pd.DataFrame(
        {"a": ["x"] * 30 + ["y"] * 30, "b": ["u"] * 10 + ["v"] * 20 + ["u"] * 20 + ["v"] * 10}
    )
    out = run(frame, a="a", b="b")
    assert out["statistic"] == pytest.approx(6.6667, abs=1e-4)
    assert out["p_value"] == pytest.approx(0.00982, abs=1e-5)
    assert out["effect_size"]["value"] == pytest.approx(1 / 3, abs=1e-4)
    assert out["expected_below_5"] == 0 and out["significant"] and out["n_total"] == 60
    assert out["contingency"]["observed"] == [[10, 20], [20, 10]]
    assert checked(frame, out)["status"] == "pass"


def test_small_expected_counts_are_warned_about():
    frame = pd.DataFrame(
        {"a": ["x"] * 4 + ["y"] * 4, "b": ["u", "u", "u", "v", "u", "v", "v", "v"]}
    )
    out = run(frame, a="a", b="b")
    assert out["expected_below_5"] == 4
    from orchestration.response import views

    assert "4 expected counts are below 5" in views._hypothesis_citation(out, "your local file")


def test_skewed_groups_go_to_mann_whitney():
    rng = np.random.default_rng(0)
    frame = two(rng.exponential(size=40), rng.exponential(size=40))
    out = run(frame, "v", "g")
    assert out["test"] == "mann_whitney" and out["effect_size"]["name"] == "rank-biserial r"
    assert checked(frame, out)["status"] == "pass"


def test_unequal_variances_go_to_welch():
    rng = np.random.default_rng(1)
    frame = two(rng.normal(0, 1, 60), rng.normal(0, 6, 60))
    out = run(frame, "v", "g")
    assert out["test"] == "welch" and not out["assumptions"]["levene"]["equal_variance"]
    assert checked(frame, out)["status"] == "pass"


def test_three_groups_anova_and_kruskal():
    rng = np.random.default_rng(2)
    normal = pd.DataFrame({"v": rng.normal(size=90), "g": list("abc") * 30})
    out = run(normal, "v", "g")
    assert out["test"] == "anova" and out["df"] == [2, 87]
    assert out["effect_size"]["name"] == "eta squared"
    assert checked(normal, out)["status"] == "pass"
    skewed = pd.DataFrame({"v": rng.exponential(size=90), "g": list("abc") * 30})
    out = run(skewed, "v", "g")
    assert out["test"] == "kruskal" and out["effect_size"]["name"] == "epsilon squared"
    assert checked(skewed, out)["status"] == "pass"


def test_a_wrong_p_value_is_caught():
    frame = two([1, 2, 3, 4, 5], [3, 4, 5, 6, 7])
    out = run(frame, "v", "g")
    out["p_value"] = 0.04
    assert "p_value" in [d["value"] for d in checked(frame, out)["discrepancies"]]


def test_small_groups_are_dropped_and_few_groups_refused():
    frame = pd.DataFrame({"v": [1.0, 2, 3, 4, 5, 6, 7, 8, 9], "g": ["a"] * 4 + ["b"] * 4 + ["c"]})
    out = run(frame, "v", "g")
    assert out["dropped_groups"] == ["c"] and len(out["groups"]) == 2
    with pytest.raises(ValueError, match="Fewer than two"):
        run(pd.DataFrame({"v": [1.0, 2, 3, 4], "g": ["a"] * 4}), "v", "g")


def test_wrong_column_kinds_are_refused():
    frame = two([1, 2, 3, 4], [5, 6, 7, 8])
    with pytest.raises(ValueError, match="not a numeric"):
        run(frame, "g", "g")
    with pytest.raises(ValueError, match="no column"):
        run(frame, "nope", "g")


def test_constant_groups_do_not_crash():
    out = run(two([3, 3, 3, 3], [3, 3, 3, 3]), "v", "g")
    assert out["p_value"] == 1.0


def test_phrases_route_with_plural_group_names():
    schema = {
        "columns": [
            {"name": "revenue", "type": "numeric"},
            {"name": "region", "type": "categorical"},
            {"name": "segment", "type": "categorical"},
        ]
    }
    expected = ("run_hypothesis_test", {"value": "revenue", "group": "region"})
    assert route("is there a significant difference in revenue between regions", schema) == expected
    assert route("compare revenue across region", schema) == expected
    assert route("does revenue differ by the region?", schema) == expected
    assert route("is region associated with segment", schema) == (
        "run_hypothesis_test",
        {"a": "region", "b": "segment"},
    )
    assert route("compare revenue between nonsense", schema) is None


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def test_the_question_through_the_api_shows_p_effect_and_n(store):
    rng = np.random.default_rng(3)
    frame = two(rng.normal(10, 2, 50), rng.normal(12, 2, 50)).rename(
        columns={"v": "score", "g": "team"}
    )
    made = client.post(
        "/datasets/upload", files={"file": ("t.csv", frame.to_csv(index=False).encode())}
    )
    session = client.post("/sessions", json={"dataset_id": made.json()["dataset_id"]}).json()[
        "session_id"
    ]
    body = client.post(
        f"/sessions/{session}/message",
        json={"message": "is there a significant difference in score between teams"},
    ).json()
    assert body["tool"] == "run_hypothesis_test" and body["validation"] == "pass"
    assert (
        body["finding_by_rule"]
        and "p" in body["finding"]
        and "Cohen's d" in body["finding"]
        and "n=100" in body["finding"]
    )
    assert "Student t-test" in body["method_citation"] and "Shapiro-Wilk" in body["method_citation"]
    assert [c["kind"] for c in body["charts"]] == ["box"]
    assert "stats.ttest_ind" in body["code"]


def test_a_column_split_by_one_hot_encoding_is_put_back():
    rng = np.random.default_rng(5)
    region = rng.choice(["East", "West", "North"], 120)
    frame = pd.DataFrame({"revenue": rng.normal(10, 2, 120) + (region == "West") * 3})
    for name in ("East", "West", "North"):
        frame[f"region_{name}"] = region == name
    from backend.analytics.stats.hypothesis import restore_groups
    from backend.data.schema import typed

    frame = typed(frame)
    schema = {
        "columns": [
            {"name": c, "type": "numeric" if c == "revenue" else "boolean"} for c in frame.columns
        ]
    }
    assert route("is there a significant difference in revenue between region", schema) == (
        "run_hypothesis_test",
        {"value": "revenue", "group": "region"},
    )
    restored = restore_groups(frame, ["region"])
    out = run(restored, "revenue", "region")
    assert out["test"] in ("anova", "kruskal") and {g["name"] for g in out["groups"]} == {
        "East",
        "West",
        "North",
    }
    assert checked(restored, out)["status"] == "pass"
    assert (
        "region" not in restore_groups(frame.drop(columns=["region_East"]), ["region"]).columns
    )  # one level missing: not a full set
