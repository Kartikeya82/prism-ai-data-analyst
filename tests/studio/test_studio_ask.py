"""Studio Week 5: plain-English edits. Every known request is replayed on both benchmark datasets; a
rule-handled request must make no model call, and what the model returns is stood in for."""

from datetime import date

import pytest

from backend.studio import patches, profile, rules
from backend.studio import state as states
from backend.studio.spec import parse
from benchmarks.studio_requests import ONLY, REQUESTS
from orchestration import studio_tools
from tests.studio.helpers import BASE

REAL_PROPOSE = studio_tools.propose


def filled(value):
    """`{this_year}` and `{last_year}` made real, in any nesting."""
    if isinstance(value, str):
        return value.replace("{this_year}", str(date.today().year)).replace(
            "{last_year}", str(date.today().year - 1)
        )
    if isinstance(value, list):
        return [filled(v) for v in value]
    if isinstance(value, dict):
        return {k: filled(v) for k, v in value.items()}
    return value


def cases(kind: str):
    both = {r: c for r, c in REQUESTS.items() if c["on"] in ("both", kind)}
    return {**both, **ONLY[kind]}


@pytest.fixture
def starter(studio, monkeypatch):
    calls = []

    def fake(request, spec, fields):  # stands in for the model; set by each case
        calls.append(request)
        raise AssertionError("the model was called for a request a rule should answer")

    monkeypatch.setattr(studio_tools, "propose", fake)
    created = studio["client"].post(f"{BASE}/dashboards", json={"dataset_id": studio["dataset_id"]})
    assert created.status_code == 201, created.text
    return {**studio, "id": created.json()["id"], "spec": created.json()["spec"], "calls": calls}


def reply_for(model: dict, calls: list):
    def propose(request, spec, fields):
        calls.append(request)
        if model.get("tool_calls"):
            return {"ops": studio_tools.to_ops(model["tool_calls"])}
        return {"message": model["content"]}

    return propose


def test_the_starter_is_four_to_six_tiles_that_pass_the_spec_rules(starter):
    spec = parse(starter["spec"])
    assert 4 <= len(spec.tiles) <= 6
    assert {t.kind for t in spec.tiles} >= {"kpi", "line", "bar", "table"}
    assert starter["spec"]["main_date"] == "order_date"


def test_every_known_request(starter, monkeypatch):
    failures = []
    for request, case in cases(starter["kind"]).items():
        calls = []
        if case["model"]:
            monkeypatch.setattr(studio_tools, "propose", reply_for(case["model"], calls))
        else:
            monkeypatch.setattr(
                studio_tools,
                "propose",
                lambda *a, **k: (_ for _ in ()).throw(AssertionError("model called")),
            )
        got = (
            starter["client"]
            .post(f"{BASE}/dashboards/{starter['id']}/ask", json={"request": request})
            .json()
        )
        want = case["expect"]
        problem = None
        if "patch" in want:
            if got["kind"] != "patch":
                problem = f"expected a patch, got {got}"
            elif got["patch"] != filled(want["patch"]) or got["state"] != filled(want["state"]):
                problem = f"expected {filled(want)}, got patch={got['patch']} state={got['state']}"
        elif "ask" in want:
            labels = [c["label"] for c in got.get("choices", [])]
            if (
                got["kind"] != "ask"
                or want["ask"] not in got["question"]
                or labels != want["choices"]
            ):
                problem = f"expected a question {want}, got {got}"
        elif got["kind"] != "none" or want["none"] not in got["message"]:
            problem = f"expected a refusal containing {want['none']!r}, got {got}"
        if bool(case["model"]) != bool(calls):
            problem = problem or f"model calls: expected {bool(case['model'])}, made {len(calls)}"
        if problem:
            failures.append(f"{request!r}: {problem}")
    assert not failures, "\n".join(failures)


def test_a_proposed_patch_applies_and_the_result_is_a_valid_spec(starter):
    got = (
        starter["client"]
        .post(
            f"{BASE}/dashboards/{starter['id']}/ask",
            json={"request": "change the grain to quarter"},
        )
        .json()
    )
    done = starter["client"].post(
        f"{BASE}/dashboards/{starter['id']}/patch",
        json={"patch": {"ops": got["patch"]}, "summary": got["summary"]},
    )
    assert done.status_code == 200 and done.json()["can_undo"]
    assert (
        next(d for d in done.json()["spec"]["dimensions"] if d["id"] == "by_month")["grain"]
        == "quarter"
    )
    back = starter["client"].post(f"{BASE}/dashboards/{starter['id']}/undo").json()
    assert next(d for d in back["spec"]["dimensions"] if d["id"] == "by_month")["grain"] == "month"


def test_asking_changes_nothing(starter):
    before = starter["client"].get(f"{BASE}/dashboards/{starter['id']}").json()
    starter["client"].post(
        f"{BASE}/dashboards/{starter['id']}/ask", json={"request": "delete the table"}
    )
    assert (
        starter["client"].get(f"{BASE}/dashboards/{starter['id']}").json()["spec"] == before["spec"]
    )


def test_a_confirmed_patch_that_would_break_the_spec_is_refused(starter):
    bad = {"ops": [{"op": "remove", "kind": "dimension", "id": "by_month"}]}  # a tile still uses it
    refused = starter["client"].post(
        f"{BASE}/dashboards/{starter['id']}/patch", json={"patch": bad}
    )
    assert refused.status_code == 422 and refused.json()["reasons"]
    junk = starter["client"].post(
        f"{BASE}/dashboards/{starter['id']}/patch",
        json={"patch": {"ops": [{"op": "explode", "kind": "tile", "id": "x"}]}},
    )
    assert junk.status_code == 422


def test_a_request_must_say_something(starter):
    assert (
        starter["client"]
        .post(f"{BASE}/dashboards/{starter['id']}/ask", json={"request": "  "})
        .status_code
        == 422
    )
    assert (
        starter["client"]
        .post(f"{BASE}/dashboards/{starter['id']}/ask", json={"request": "x" * 501})
        .status_code
        == 422
    )


def test_filter_values_proposed_by_rule_are_valid_state(starter, monkeypatch):
    got = (
        starter["client"]
        .post(
            f"{BASE}/dashboards/{starter['id']}/ask",
            json={"request": "only last year using shipment_date"},
        )
        .json()
    )
    new = patches.apply(starter["spec"], patches.parse_patch({"ops": got["patch"]}))
    assert states.parse(parse(new), got["state"])


def test_the_model_is_given_the_fields_and_the_spec_and_its_answer_is_kept(starter, monkeypatch):
    seen = []

    def fake_complete(messages, tools, tier):
        seen.append((messages, tools, tier))
        return {
            "content": None,
            "tool_calls": [
                {
                    "name": "propose_patch",
                    "arguments": {
                        "ops": [
                            {
                                "op": "add",
                                "kind": "filter",
                                "id": "p",
                                "value": {"field": "product", "kind": "category"},
                            }
                        ]
                    },
                }
            ],
        }

    monkeypatch.setattr(
        studio_tools, "propose", REAL_PROPOSE
    )  # the real one, with the model call stood in for
    monkeypatch.setattr(studio_tools, "complete", fake_complete)
    studio_tools._ANSWERS.clear()
    for _ in range(2):
        got = (
            starter["client"]
            .post(
                f"{BASE}/dashboards/{starter['id']}/ask", json={"request": "let me pick products"}
            )
            .json()
        )
        assert got["kind"] == "patch" and got["source"] == "model"
    assert len(seen) == 1  # the second ask came from the cache
    system = seen[0][0][0]["content"]
    assert "region" in system and "order_date" in system and seen[0][2] == "light"
    assert [t["function"]["name"] for t in seen[0][1]] == ["propose_patch"]


def test_a_failure_to_reach_the_model_is_a_sentence_not_a_crash(starter, monkeypatch):
    def down(*a, **k):
        raise RuntimeError("no key")

    monkeypatch.setattr(studio_tools, "propose", REAL_PROPOSE)
    monkeypatch.setattr(studio_tools, "complete", down)
    studio_tools._ANSWERS.clear()
    got = (
        starter["client"]
        .post(f"{BASE}/dashboards/{starter['id']}/ask", json={"request": "make this nicer please"})
        .json()
    )
    assert got["kind"] == "none" and "could not be reached" in got["message"]


def test_profile_lists_every_value_of_a_small_column(starter):
    data = profile.build(starter["dataset_id"])
    status = next(c for c in data["columns"] if c["name"] == "status")
    assert set(status["values"]) >= {"completed", "cancelled"} and status["distinct"] == len(
        status["values"]
    )
    amount = next(c for c in data["columns"] if c["name"] == "amount")
    assert (amount["min"] < 0) == (starter["kind"] == "hard")
    assert rules.handle("zzz", starter["spec"], data) is None
