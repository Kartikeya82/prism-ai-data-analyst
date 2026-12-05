from datetime import datetime

import pytest

from backend.data import registry
from backend.db import sqlite

SCHEMA = {
    "columns": [{"name": "a", "type": "numeric", "null_count": 0}],
    "row_count": 1,
    "file_size": 4,
}


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")
    return tmp_path / "store"


def test_add_and_get_round_trip(tmp_path):
    registry.add("abc", "a.csv", tmp_path / "abc.csv", SCHEMA)

    record = registry.get("abc")

    assert record["name"] == "a.csv"
    assert record["path"] == str(tmp_path / "abc.csv")
    assert record["schema"] == SCHEMA
    assert datetime.fromisoformat(record["created_at"]).tzinfo is not None


def test_get_unknown_returns_none():
    assert registry.get("missing") is None


def test_creates_store_folder(store):
    registry.get("missing")
    assert (store / "prism.db").exists()
