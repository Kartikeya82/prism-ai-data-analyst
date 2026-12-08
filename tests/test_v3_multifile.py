"""Plan v3 Priority 2: workbooks with several sheets, joins and stacks.

The last test is the plan's "Done when": load a two-sheet workbook, ask about the first sheet,
join it to the second, ask about the result, and every answer passes validation.
"""

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.analytics.validation import combine_verifier
from backend.data import join_handler, origins, versions
from backend.db import sqlite
from backend.main import app
from orchestration import graph
from orchestration.response import views
from orchestration.response.validator import validate_response
from orchestration.tools import combine_tools

client = TestClient(app, base_url="http://localhost")

ORDERS = pd.DataFrame(
    {
        "region": ["North", "South", "North", "West", None, "East"],
        "revenue": [10.0, 20.0, 30.0, 40.0, 50.0, 60.0],
    }
)
MANAGERS = pd.DataFrame({"Region": ["North", "South", "West"], "manager": ["Ana", "Bo", "Ana"]})


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    return tmp_path


def workbook(**sheets) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer) as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
    return buffer.getvalue()


def upload(name: str, content: bytes) -> dict:
    response = client.post("/datasets/upload", files={"file": (name, content)})
    assert response.status_code == 201, response.text
    return response.json()


def csv(name: str, frame: pd.DataFrame) -> str:
    return upload(name, frame.to_csv(index=False).encode())["dataset_id"]


def session_for(dataset_id: str) -> str:
    return client.post("/sessions", json={"dataset_id": dataset_id}).json()["session_id"]


def test_each_sheet_becomes_a_table_and_an_empty_one_is_reported():
    body = upload("shop.xlsx", workbook(Orders=ORDERS, Notes=pd.DataFrame(), Managers=MANAGERS))

    assert [s["name"] for s in body["sheets"]] == ["shop - Orders", "shop - Managers"]
    assert body["skipped"] == [{"sheet": "Notes", "reason": "It has no data."}]
    orders = body["sheets"][0]
    assert orders["schema"]["row_count"] == 6
    rows = client.get(f"/datasets/{orders['dataset_id']}/preview").json()["rows"]
    assert [r[1] for r in rows] == ORDERS["revenue"].tolist()
    assert origins.describe(orders["dataset_id"]) == "the sheet Orders of your workbook shop.xlsx"
    source = {"dataset_id": orders["dataset_id"]}
    assert "sheet_name='Orders'" in views._load_line(source)
    listed = {d["dataset_id"] for d in client.get("/datasets").json()["datasets"]}
    assert {s["dataset_id"] for s in body["sheets"]} <= listed


def test_a_sheet_that_cannot_be_read_is_skipped_with_its_reason():
    bad = pd.DataFrame([[1, 2]], columns=["a", "A"])
    body = upload("shop.xlsx", workbook(Orders=ORDERS, Bad=bad))

    assert body["skipped"] == [{"sheet": "Bad", "reason": "Two columns have the same name."}]


def test_a_workbook_of_one_sheet_loads_as_before():
    body = upload("one.xlsx", workbook(Orders=ORDERS))

    assert body["name"] == "one.xlsx" and body["schema"]["row_count"] == 6


def test_a_workbook_with_no_table_is_refused():
    response = client.post(
        "/datasets/upload",
        files={"file": ("empty.xlsx", workbook(A=pd.DataFrame(), B=pd.DataFrame()))},
    )

    assert response.status_code == 422 and "No sheet holds a table" in response.json()["detail"]


def test_version_names_keep_dots_that_are_not_extensions():
    assert versions.stem_of("sales.2026.csv") == "sales.2026"
    assert versions.stem_of("shop - Q1.v2") == "shop - Q1.v2"


def test_join_preview_counts_and_empty_keys_never_match():
    right = pd.DataFrame({"region": ["North", None], "manager": ["Ana", "Nobody"]})
    candidates = join_handler.detect_join_key(ORDERS, right)
    preview = join_handler.preview_join(ORDERS, right, "region", "region")

    assert candidates[0]["column"] == "region"
    assert (preview["left_matched"], preview["left_unmatched"]) == (2, 4)
    assert preview["rows"] == {"inner": 2, "left": 6, "outer": 7}
    for mode, expected in preview["rows"].items():
        joined, _ = join_handler.join_tables(ORDERS, right, "region", mode, "region", "m.csv")
        assert len(joined) == expected, mode
        assert not (
            (joined["region"].isna()) & (joined["manager"] == "Nobody") & joined["revenue"].notna()
        ).any()
        verdict = combine_verifier.verify_join(ORDERS, right, "region", "region", mode, joined, {})
        assert verdict["status"] == "pass", verdict["discrepancies"]


def test_a_many_to_many_join_warns_that_totals_inflate():
    right = pd.DataFrame({"region": ["North", "North"], "rep": ["Ana", "Bo"]})
    preview = join_handler.preview_join(ORDERS, right, "region", "region")

    assert preview["left_repeated"] == 2 and preview["right_repeated"] == 2
    assert "totals of its columns will be too high" in preview["warnings"][0]


def test_a_tampered_join_fails_the_check():
    right = MANAGERS.rename(columns={"Region": "region"})
    joined, _ = join_handler.join_tables(ORDERS, right, "region", "inner", "region", "m.csv")
    joined.loc[0, "revenue"] += 1

    verdict = combine_verifier.verify_join(ORDERS, right, "region", "region", "inner", joined, {})

    assert verdict["status"] == "fail"
    assert verdict["discrepancies"][0]["value"] == "joined.revenue.total"


def test_clashing_names_are_renamed():
    right = pd.DataFrame({"region": ["North"], "Revenue": [1.0]})
    joined, renamed = join_handler.join_tables(
        ORDERS, right, "region", "left", "region", "targets 2026.csv"
    )

    assert renamed == {"Revenue": "Revenue_targets_2026"}
    assert list(joined.columns) == ["region", "revenue", "Revenue_targets_2026"]


def test_stacking_asks_before_dropping_or_filling():
    first = csv("jan.csv", ORDERS)
    second = csv("feb.csv", ORDERS.assign(channel="web"))
    ids = [first, second]

    asked = combine_tools.stack_files({"dataset_ids": ids, "on_mismatch": "ask"})
    assert asked["schema"] is None
    assert asked["differences"] == [{"column": "channel", "missing_from": ["jan.csv"], "types": {}}]

    for choice, columns in [("drop", 3), ("fill_null", 4)]:
        target = sqlite.STORE / f"{choice}.parquet"
        out = combine_tools.stack_files(
            {"dataset_ids": ids, "on_mismatch": choice, "target": str(target)}
        )
        assert out["validation"]["status"] == "pass", out["validation"]["discrepancies"]
        saved = pd.read_parquet(target)
        assert len(saved) == 12 and len(saved.columns) == columns
        assert saved.groupby("source_file")["revenue"].sum().tolist() == [210.0, 210.0]


def test_a_tampered_stack_fails_the_check():
    frames = {"a": ORDERS.astype("string"), "b": ORDERS.astype("string")}
    stacked, _ = join_handler.stack_files(frames, "ask")

    verdict = combine_verifier.verify_stack(frames, "ask", stacked.iloc[1:])

    assert verdict["status"] == "fail"


class Model:
    sql = 'SELECT "region", SUM("revenue") AS total FROM data GROUP BY "region"'

    def __call__(self, messages, tools, tier):
        if tier == "light":
            return {
                "content": None,
                "tool_calls": [{"name": "run_sql_query", "arguments": {"query": self.sql}}],
            }
        return {"content": "Done.", "tool_calls": []}


def test_done_when_two_sheets_are_asked_joined_and_asked_again(monkeypatch):
    model = Model()
    monkeypatch.setattr(graph, "complete", model)
    body = upload("shop.xlsx", workbook(Orders=ORDERS, Managers=MANAGERS))
    orders, managers = (s["dataset_id"] for s in body["sheets"])
    session = session_for(orders)

    first = client.post(
        f"/sessions/{session}/message", json={"message": "total revenue by region"}
    ).json()
    assert validate_response(first) == [] and first["validation"] == "pass"
    assert first["checks"]["checked"] > 0
    assert "sheet Orders of your workbook shop.xlsx" in first["method_citation"]

    preview = client.post(
        f"/sessions/{session}/combine", json={"kind": "join", "others": [managers]}
    ).json()
    assert preview["key"] == "region" and preview["left_matched"] == 4
    joined = client.post(
        f"/sessions/{session}/combine/{preview['plan_id']}", json={"mode": "inner"}
    )
    assert joined.status_code == 200, joined.text
    answer = joined.json()
    assert validate_response(answer) == [] and answer["validation"] == "pass"
    assert answer["dataset"]["schema"]["row_count"] == 4

    model.sql = 'SELECT "manager", AVG("revenue") AS average FROM data GROUP BY "manager"'
    second = client.post(
        f"/sessions/{session}/message", json={"message": "average revenue by manager"}
    ).json()
    assert validate_response(second) == [] and second["validation"] == "pass"
    assert second["checks"]["checked"] > 0
    assert dict(second["result"]["rows"]) == {"Ana": pytest.approx(80 / 3), "Bo": 20.0}


def test_sheets_with_gaps_and_dates_can_be_stacked():
    first = ORDERS.assign(day=pd.date_range("2026-01-01", periods=6), n=[1, None, 3, 4, 5, 6])
    body = upload("two.xlsx", workbook(A=first, B=first))
    ids = [s["dataset_id"] for s in body["sheets"]]
    target = sqlite.STORE / "stack.parquet"

    out = combine_tools.stack_files(
        {"dataset_ids": ids, "on_mismatch": "ask", "target": str(target)}
    )

    assert out["validation"]["status"] == "pass", out["validation"]["discrepancies"]
    kinds = {c["name"]: c["type"] for c in out["schema"]["columns"]}
    assert kinds["day"] == "datetime" and kinds["n"] == "numeric"
