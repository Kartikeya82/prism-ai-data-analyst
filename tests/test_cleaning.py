"""Week 10: finding and fixing data problems, on a table whose answers are known by hand."""

import pandas as pd
import pytest

from backend.analytics.cleaning import applier, detector, planner
from backend.analytics.validation import verifier
from backend.data import registry, versions
from backend.data.schema import detect_schema, read_table
from backend.db import sqlite
from orchestration.tools import cleaning_tools


def build() -> pd.DataFrame:
    """20 rows: rows 1 to 19, then a copy of row 1.

    price: rows 3 and 7 missing. Median 105 with the copy, 110 without it.
    city: row 19 missing; Paris 9 with the copy, Paris 8 and Lyon 8 without it (a tie).
    notes: 13 of 20 missing. amount_text: 'unreadable' once in 20. zip: leading zeros. when: 'unknown' once.
    """
    rows = []
    for i in range(1, 20):
        rows.append(
            {
                "id": str(i),
                "price": None if i in (3, 7) else str(10 * i),
                "city": "Paris" if i <= 8 else "Lyon" if i <= 16 else "Nice" if i <= 18 else None,
                "notes": f"note {i}" if i <= 6 else None,
                "amount_text": "unreadable" if i == 5 else str(i * 1.5),
                "zip": f"{i:05d}",
                "when": "unknown" if i == 19 else f"2024-01-{i:02d}",
            }
        )
    rows.append(dict(rows[0]))
    return pd.DataFrame(rows, dtype=object)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


@pytest.fixture
def frame() -> pd.DataFrame:
    return build()


def by_kind(steps):
    return {(s["kind"], s["column"]): s for s in steps}


def test_issues_found(frame):
    found = detector.detect(frame)
    assert found["row_count"] == 20 and found["duplicate_rows"] == 1
    columns = {c["column"]: c for c in found["columns"]}
    assert columns["price"]["null_count"] == 2 and columns["price"]["type"] == "numeric"
    assert columns["price"]["fill"]["value"] == 105.0
    assert columns["city"]["fill"] == {"value": "Paris", "count": 9}
    assert columns["notes"]["high_null"] and not columns["price"]["high_null"]
    assert columns["amount_text"]["suggested_type"] == "numeric"
    assert columns["amount_text"]["unparsed_count"] == 1
    assert columns["amount_text"]["examples"] == ["unreadable"]
    assert columns["when"]["suggested_type"] == "datetime"
    assert columns["zip"]["suggested_type"] is None  # leading zeros: an identifier


def test_plan_has_exactly_these_steps(frame):
    steps, flagged = planner.plan(detector.detect(frame))
    assert [(s["kind"], s["column"], s["default_on"]) for s in steps] == [
        ("drop_column", "notes", False),
        ("cast_numeric", "amount_text", True),
        ("cast_datetime", "when", True),
        ("drop_duplicates", None, True),
        ("impute_median", "price", True),
        ("impute_mode", "city", True),
    ]
    assert [s["id"] for s in steps] == ["s1", "s2", "s3", "s4", "s5", "s6"]
    assert flagged == []
    found = by_kind(steps)
    assert found[("drop_duplicates", None)]["citation"] == (
        "Removed 1 duplicate rows (identical to an earlier row in every column); 19 rows remain."
    )
    assert found[("drop_column", "notes")]["citation"] == (
        "Dropped notes because 65.0% of its values are missing (over 50%)."
    )
    assert found[("cast_numeric", "amount_text")]["citation"] == (
        "Converted amount_text to numbers because 95.0% of its values are numbers; "
        "1 that were not ('unreadable') became missing."
    )


def test_apply_all_gives_the_hand_built_table(frame):
    steps, _ = planner.plan(detector.detect(frame))
    cleaned, applied = applier.apply_cleaning_plan(frame, steps)
    assert len(cleaned) == 19 and "notes" not in cleaned.columns
    assert cleaned["price"].isna().sum() == 0
    assert cleaned.loc[2, "price"] == 110.0  # the median once the copy is gone
    assert cleaned.loc[18, "city"] == "Lyon"  # a tie goes to the first alphabetically
    assert cleaned["amount_text"].isna().sum() == 1
    assert cleaned["when"].isna().sum() == 1
    assert cleaned["zip"].tolist()[0] == "00001"
    median = next(a for a in applied if a["kind"] == "impute_median")
    assert median["parameters"] == {"missing": 2, "value": 110.0, "count": 0}
    assert median["citation"] == (
        "Imputed 2 missing values in price with the median (110) because the column is numeric; "
        "the median is not pulled by outliers."
    )
    mode = next(a for a in applied if a["kind"] == "impute_mode")
    assert mode["citation"] == (
        "Imputed 1 missing values in city with the most frequent value (Lyon, 8 rows) because "
        "the column is categorical."
    )


def test_a_subset_changes_only_what_was_approved(frame):
    steps, _ = planner.plan(detector.detect(frame))
    only = [s for s in steps if s["kind"] == "drop_duplicates"]
    cleaned, applied = applier.apply_cleaning_plan(frame, only)
    assert len(cleaned) == 19 and list(cleaned.columns) == list(frame.columns)
    assert cleaned["price"].isna().sum() == 2 and len(applied) == 1


def test_applying_twice_gives_the_same_table(frame):
    steps, _ = planner.plan(detector.detect(frame))
    first, _ = applier.apply_cleaning_plan(frame, steps)
    second, _ = applier.apply_cleaning_plan(frame, steps)
    pd.testing.assert_frame_equal(first, second)


def test_the_verifier_agrees_with_a_correct_run(frame):
    from backend.data.schema import typed

    steps, _ = planner.plan(detector.detect(frame))
    cleaned, applied = applier.apply_cleaning_plan(frame, steps)
    verdict = verifier.verify_cleaning(frame, applied, typed(cleaned.copy()))
    assert verdict["status"] == "pass", verdict["discrepancies"]
    assert "price.imputed_value" in verdict["checked_values"]


def test_the_verifier_catches_a_wrong_median(frame):
    from backend.data.schema import typed

    steps, _ = planner.plan(detector.detect(frame))
    cleaned, applied = applier.apply_cleaning_plan(frame, steps)
    next(a for a in applied if a["kind"] == "impute_median")["parameters"]["value"] = 999.0
    verdict = verifier.verify_cleaning(frame, applied, typed(cleaned.copy()))
    assert verdict["status"] == "fail"
    assert [d["value"] for d in verdict["discrepancies"]] == ["price.imputed_value"]


def test_the_verifier_catches_a_wrong_table(frame):
    from backend.data.schema import typed

    steps, _ = planner.plan(detector.detect(frame))
    cleaned, applied = applier.apply_cleaning_plan(frame, steps)
    cleaned.loc[0, "price"] = 1.0
    verdict = verifier.verify_cleaning(frame, applied, typed(cleaned.copy()))
    assert "cleaned_table" in [d["value"] for d in verdict["discrepancies"]]


def test_issue_counts_are_verified(frame):
    found = detector.detect(frame)
    assert verifier.verify_issues(frame, found)["status"] == "pass"
    found["duplicate_rows"] = 2
    assert verifier.verify_issues(frame, found)["status"] == "fail"


def test_a_clean_table_has_nothing_to_do():
    tidy = pd.DataFrame({"a": ["1", "2", "3"], "b": ["x", "y", "z"]})
    steps, flagged = planner.plan(detector.detect(tidy))
    assert steps == [] and flagged == []


def test_missing_dates_are_reported_not_filled():
    table = pd.DataFrame({"d": ["2024-01-01", None, "2024-01-03"], "n": ["1", "2", "3"]})
    steps, flagged = planner.plan(detector.detect(table))
    assert steps == [] and "d: 1 missing dates" in flagged[0]


def test_the_tool_writes_and_reads_back_a_version(store, tmp_path, frame):
    csv = tmp_path / "shop.csv"
    frame.to_csv(csv, index=False)
    registry.add("cleaning-root", "shop.csv", csv, detect_schema(csv))
    plan = cleaning_tools._propose({"path": str(csv)})
    assert len(plan["steps"]) == 6
    target = tmp_path / "shop_v2.parquet"
    out = cleaning_tools.apply_cleaning_plan(
        {"dataset_id": "cleaning-root", "steps": plan["steps"], "target": str(target)}
    )
    assert out["validation"]["status"] == "pass", out["validation"]["discrepancies"]
    assert out["rows_before"] == 20 and out["rows_after"] == 19
    assert out["schema"]["row_count"] == 19
    assert {c["name"]: c["null_count"] for c in out["schema"]["columns"]}["price"] == 0
    assert target.exists() and read_table(target).shape == (19, 6)


def test_versions_are_named_and_linked_in_order(store, tmp_path):
    csv = tmp_path / "sales.csv"
    csv.write_text("a" + chr(10) + "1" + chr(10))
    registry.add("v1", "sales.csv", csv, detect_schema(csv))
    assert versions.next_name("v1") == (2, "sales_v2.parquet")
    versions.add("v2", "v1", [{"id": "s1"}], 10, 9)
    assert versions.next_name("v2") == (3, "sales_v3.parquet")
    versions.add("v3", "v2", [{"id": "s2"}], 9, 9)
    assert [(h["id"], h["number"], h["root_id"]) for h in versions.history("v3")] == [
        ("v2", 2, "v1"),
        ("v3", 3, "v1"),
    ]
    assert versions.history("v1") == []
    assert versions.get("v3")["parent_id"] == "v2"


# ---- the whole flow through the API, with no model call

import sqlite3
from contextlib import closing

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app, base_url="http://localhost")


def upload(frame):
    csv = frame.to_csv(index=False).encode()
    made = client.post("/datasets/upload", files={"file": ("shop.csv", csv, "text/csv")})
    assert made.status_code == 201
    return made.json()["dataset_id"]


def ask(session, text):
    return client.post(f"/sessions/{session}/message", json={"message": text})


def test_clean_this_dataset_then_approve_a_subset(store, frame):
    dataset = upload(frame)
    session = client.post("/sessions", json={"dataset_id": dataset}).json()["session_id"]

    proposal = ask(session, "clean this dataset")
    assert proposal.status_code == 200
    body = proposal.json()
    assert body["tool"] == "propose_cleaning_plan" and body["plan_id"]
    steps = body["cleaning"]["steps"]
    assert [s["id"] for s in steps] == ["s1", "s2", "s3", "s4", "s5", "s6"]
    dup = next(s["id"] for s in steps if s["kind"] == "drop_duplicates")
    median = next(s["id"] for s in steps if s["kind"] == "impute_median")
    assert body["validation"] == "pass" and body["finding_by_rule"]
    plan = body["plan_id"]

    unknown = client.post(f"/sessions/{session}/cleaning/{plan}", json={"approved": ["s99"]})
    assert unknown.status_code == 422
    empty = client.post(f"/sessions/{session}/cleaning/{plan}", json={"approved": []})
    assert empty.status_code == 422
    missing = client.post(f"/sessions/{session}/cleaning/nope", json={"approved": [dup]})
    assert missing.status_code == 404

    # Duplicates and the price gaps only; the column drop and conversions stay out.
    done = client.post(f"/sessions/{session}/cleaning/{plan}", json={"approved": [dup, median]})
    assert done.status_code == 200, done.text
    version = done.json()
    assert version["version"]["rows_before"] == 20 and version["version"]["rows_after"] == 19
    assert version["dataset"]["name"] == "shop_v2.parquet"
    assert version["validation"] == "pass"
    assert version["dataset"]["schema"]["row_count"] == 19

    # The conversation now answers from the cleaned version.
    described = ask(session, "describe this dataset").json()
    assert described["finding"].startswith("19 rows")
    again = client.post(f"/sessions/{session}/cleaning/{plan}", json={"approved": [dup]})
    assert again.status_code == 404  # that plan belonged to the old version

    second = ask(session, "clean this dataset").json()
    assert second["plan_id"] and second["plan_id"] != plan
    third = client.post(
        f"/sessions/{session}/cleaning/{second['plan_id']}", json={"approved": ["s1"]}
    )
    assert third.json()["dataset"]["name"] == "shop_v3.parquet"
    assert (
        client.get(f"/datasets/{third.json()['dataset']['dataset_id']}/preview").status_code == 200
    )


def test_a_clean_dataset_has_no_plan(store):
    dataset = upload(pd.DataFrame({"a": ["1", "2", "3"], "b": ["x", "y", "z"]}))
    session = client.post("/sessions", json={"dataset_id": dataset}).json()["session_id"]
    body = ask(session, "clean the data").json()
    assert body["plan_id"] is None and body["cleaning"]["steps"] == []
    assert body["finding"].startswith("No issues found")


def test_a_database_table_is_checked_but_never_cleaned(store, tmp_path):
    path = tmp_path / "shop.db"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE sales (a INTEGER, b TEXT)")
        connection.execute("INSERT INTO sales VALUES (1, 'x'), (1, 'x'), (NULL, 'y')")
    session = client.post("/sessions", json={"database": str(path), "table": "sales"}).json()[
        "session_id"
    ]
    quality = ask(session, "check the data quality").json()
    assert quality["tool"] == "detect_issues" and "1 duplicate rows" in quality["finding"]
    cleaning = ask(session, "clean this table").json()
    assert "never changed" in cleaning["finding"] and cleaning["plan_id"] is None
