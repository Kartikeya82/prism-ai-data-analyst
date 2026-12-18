"""Studio v2, Week 15: plain English across a link. 'Sales by customer segment' resolves to the linked table's
column; when two linked tables offer a column of the same name the question names the tables; a rule-handled
request makes no model call, and the model is told how a linked field may be used. The known requests are in
benchmarks/studio_requests.py (LINKED, LINKED_TWO)."""

import pytest

from backend.studio.spec import parse
from benchmarks.studio_requests import LINKED, LINKED_TWO
from orchestration import studio_tools
from tests.studio.helpers import BASE
from tests.studio.linked import (  # noqa: F401
    accept,
    accept_both,
    files,
    finished,
    linked,
    spec_body,
    upload,
)
from tests.studio.test_studio_ask import reply_for


def check(client, dashboard_id: str, request: str, case: dict, calls: list) -> str | None:
    got = client.post(f"{BASE}/dashboards/{dashboard_id}/ask", json={"request": request}).json()
    want = case["expect"]
    if "patch" in want:
        if got["kind"] != "patch":
            return f"expected a patch, got {got}"
        if got["patch"] != want["patch"] or got["state"] != want["state"]:
            return f"expected {want}, got patch={got['patch']} state={got['state']}"
    elif "ask" in want:
        labels = [c["label"] for c in got.get("choices", [])]
        if got["kind"] != "ask" or want["ask"] not in got["question"] or labels != want["choices"]:
            return f"expected a question {want}, got {got}"
    if bool(case["model"]) != bool(calls):
        return f"model calls: expected {bool(case['model'])}, made {len(calls)}"
    return None


def replay(client, dashboard_id: str, cases: dict, monkeypatch) -> list[str]:
    failures = []
    for request, case in cases.items():
        calls: list = []
        if case["model"]:
            monkeypatch.setattr(studio_tools, "propose", reply_for(case["model"], calls))
        else:
            monkeypatch.setattr(
                studio_tools,
                "propose",
                lambda *a, **k: (_ for _ in ()).throw(AssertionError("model called")),
            )
        if problem := check(client, dashboard_id, request, case, calls):
            failures.append(f"{request!r}: {problem}")
    return failures


def test_every_known_linked_request(linked, monkeypatch):
    accept_both(linked)
    made = spec_body(linked, [])
    failures = replay(linked["client"], made["id"], LINKED, monkeypatch)
    assert not failures, "\n".join(failures)


def test_a_proposed_linked_change_applies_and_runs(linked, monkeypatch):
    accept_both(linked)
    made = spec_body(linked, [])
    monkeypatch.setattr(studio_tools, "propose", lambda *a, **k: {"message": "no model"})
    client = linked["client"]
    asked = client.post(
        f"{BASE}/dashboards/{made['id']}/ask",
        json={"request": "make a pie chart of total by customer segment"},
    ).json()
    applied = client.post(
        f"{BASE}/dashboards/{made['id']}/patch",
        json={"patch": {"ops": asked["patch"]}, "summary": asked["summary"]},
    )
    assert applied.status_code == 200, applied.text
    spec = parse(applied.json()["spec"])
    assert "customers_unique.segment" in [d.field for d in spec.dimensions]
    assert [t.alias for t in spec.tables] == ["customers_unique", "products"]
    tiles = finished({**linked, "id": made["id"]})
    pie = tiles["pie_by_customers_unique_segment"]
    assert pie["status"] == "done" and pie["level"] == "Verified", pie
    assert "Unknown" in [label for label, _ in pie["rows"]]


def test_two_tables_with_the_same_column_ask_which_table(linked, monkeypatch):
    accept_both(linked)
    alt = linked["frames"]["customers_unique"]
    alt_id = upload(linked, "customers_alt.parquet", alt)
    linked["ids"]["customers_alt"] = alt_id
    accept(linked, "customers_alt", "customer_id")
    made = spec_body(linked, [])
    assert {t["alias"] for t in made["created"]["spec"]["tables"]} == {
        "customers_alt",
        "customers_unique",
        "products",
    }
    failures = replay(linked["client"], made["id"], LINKED_TWO, monkeypatch)
    assert not failures, "\n".join(failures)


def test_the_model_is_told_how_a_linked_field_may_be_used():
    spec = {
        "main_date": None,
        "measures": [],
        "dimensions": [],
        "filters": [],
        "tiles": [],
        "tables": [{"alias": "customers"}],
    }
    prompt = studio_tools._system(spec, [{"name": "customers.segment", "type": "categorical"}])
    assert "table.column" in prompt and "never as the field of a measure" in prompt
    assert "ask which table" in prompt
    plain = studio_tools._system({**spec, "tables": []}, [])
    assert "table.column" not in plain  # a dashboard with no links reads as it did


@pytest.mark.parametrize("request_text", ["only Consumer", "rank customer segment by total"])
def test_a_rule_answers_without_a_model(linked, monkeypatch, request_text):
    accept_both(linked)
    made = spec_body(linked, [])
    monkeypatch.setattr(
        studio_tools,
        "propose",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("model called")),
    )
    got = linked["client"].post(
        f"{BASE}/dashboards/{made['id']}/ask", json={"request": request_text}
    )
    assert got.json()["kind"] == "patch" and got.json()["source"] == "rules"


def test_the_model_is_told_which_page_is_open_and_which_page_each_tile_is_on():
    spec = {
        "main_date": None,
        "measures": [],
        "dimensions": [],
        "filters": [],
        "tables": [],
        "pages": [{"id": "page1"}, {"id": "details"}],
        "tiles": [
            {"id": "a", "kind": "bar", "title": "A"},
            {"id": "b", "kind": "bar", "title": "B", "page": "details"},
        ],
    }
    prompt = studio_tools._system(spec, [], "details")
    assert (
        "looking at the page 'details'" in prompt
        and '"page": "page1"' in prompt
        and '"page": "details"' in prompt
    )
    assert "looking at the page" not in studio_tools._system(spec, [])
    assert "looking at the page" not in studio_tools._system(
        {**spec, "pages": [{"id": "page1"}]}, [], "page1"
    )
