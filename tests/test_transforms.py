"""Week 11 helpers: tables whose answers are worked out by hand."""

import math

import numpy as np
import pandas as pd
import pytest

from backend.analytics.cleaning import transforms
from backend.analytics.validation import verifier
from backend.data.schema import typed
from orchestration.routing import route


def table(**columns) -> pd.DataFrame:
    return typed(pd.DataFrame(columns))


def run(frame, planner, *arguments):
    steps, flagged = planner(frame, *arguments)
    after, applied = transforms.apply_transformations(frame, steps)
    return steps, flagged, after, applied


def verdict(frame, applied, after):
    return verifier.verify_transform(frame, applied, after)


# ---- the whole flow through the API: clean, encode, scale, add date parts

from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app

client = TestClient(app, base_url="http://localhost")


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def ask(session, text):
    return client.post(f"/sessions/{session}/message", json={"message": text})


def apply_all(session, body):
    ticked = [s["id"] for s in body["cleaning"]["steps"] if s["default_on"]]
    done = client.post(f"/sessions/{session}/cleaning/{body['plan_id']}", json={"approved": ticked})
    assert done.status_code == 200, done.text
    return done.json()


def test_encode_scale_and_features_make_versions_in_a_row(store):
    rows = 12
    frame = pd.DataFrame(
        {
            "city": ["Paris", "Rome", "Berlin"] * 4,
            "price": [10.0 * (i + 1) for i in range(rows)],
            "day": [f"2024-01-{i + 1:02d}" for i in range(rows)],
        }
    )
    csv = frame.to_csv(index=False).encode()
    made = client.post("/datasets/upload", files={"file": ("shop.csv", csv, "text/csv")})
    session = client.post("/sessions", json={"dataset_id": made.json()["dataset_id"]}).json()[
        "session_id"
    ]

    names = []
    for phrase, count in [
        ("encode the categorical columns", 1),
        ("scale the numeric columns", 1),
        ("create features", 1),
    ]:
        body = ask(session, phrase).json()
        assert body["plan_id"] and len(body["cleaning"]["steps"]) == count, phrase
        assert body["validation"] == "pass" and body["finding_by_rule"]
        done = apply_all(session, body)
        assert done["validation"] == "pass"
        names.append(done["dataset"]["name"])
    assert names == ["shop_v2.parquet", "shop_v3.parquet", "shop_v4.parquet"]

    columns = [c["name"] for c in done["dataset"]["schema"]["columns"]]
    assert columns[:4] == ["city_Berlin", "city_Paris", "city_Rome", "price"]
    assert "day_year" in columns and "day_is_weekend" in columns
    history = done["result"]["rows"]
    assert [row[0] for row in history] == ["v2", "v3", "v4", "v4"][: len(history)] or len(
        history
    ) == 3
    assert {row[0] for row in history} == {"v2", "v3", "v4"}


def test_a_database_table_is_refused(store, tmp_path):
    import sqlite3
    from contextlib import closing

    path = tmp_path / "shop.db"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE t (a TEXT)")
        connection.execute("INSERT INTO t VALUES ('x'), ('y')")
    session = client.post("/sessions", json={"database": str(path), "table": "t"}).json()[
        "session_id"
    ]
    body = ask(session, "encode the categorical columns").json()
    assert "never changed" in body["finding"] and body["plan_id"] is None
