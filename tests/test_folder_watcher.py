"""A file dropped in a watched folder becomes a dataset, and its column changes are recorded."""

import time

import pytest
from fastapi.testclient import TestClient

from backend.data import folder_watcher, registry, sources
from backend.db import sqlite
from backend.main import app

client = TestClient(app, base_url="http://localhost")


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")
    monkeypatch.setattr(folder_watcher, "_observers", {})
    yield
    folder_watcher.stop_all()


def waiting(check, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := check():
            return found
        time.sleep(0.1)
    raise AssertionError("it did not happen in time")


def test_diff_names_added_removed_and_retyped_columns():
    found = sources.diff(
        {"a": "numeric", "b": "categorical", "c": "numeric"},
        {"a": "categorical", "c": "numeric", "d": "numeric"},
    )
    assert found == {
        "added": ["d"],
        "removed": ["b"],
        "changed": [{"column": "a", "from": "numeric", "to": "categorical"}],
    }


def test_the_first_arrival_has_no_diff_and_the_second_shows_the_change(store, tmp_path):
    source = sources.add("folder", str(tmp_path))
    first, second = tmp_path / "one.csv", tmp_path / "two.csv"
    first.write_text("a,b\n1,x\n2,y\n3,x\n")
    second.write_text("a,c\n1,5\n2,6\n3,7\n")
    folder_watcher.take_in(source["id"], first, settle=0.05)
    folder_watcher.take_in(source["id"], second, settle=0.05)
    older, newer = reversed(sources.events(source["id"]))
    assert older["diff"] is None and older["rows"] == 3
    assert newer["diff"]["added"] == ["c"] and newer["diff"]["removed"] == ["b"]
    assert registry.get(newer["dataset_id"])["name"] == "two.csv"


def test_a_file_that_cannot_be_read_is_an_error_event_not_a_crash(store, tmp_path):
    source = sources.add("folder", str(tmp_path))
    bad = tmp_path / "bad.json"
    bad.write_text("this is not json")
    folder_watcher.take_in(source["id"], bad, settle=0.05)
    (event,) = sources.events(source["id"])
    assert event["dataset_id"] is None and "bad.json" in event["error"]


def test_a_real_file_dropped_in_a_watched_folder_arrives(store, tmp_path):
    folder = tmp_path / "inbox"
    folder.mkdir()
    made = client.post("/sources/folder", json={"path": str(folder)})
    assert made.status_code == 201
    (folder / "notes.txt").write_text("ignored: not a data file")
    (folder / "sales.csv").write_text("region,total\nEast,10\nWest,20\n")
    (event,) = waiting(lambda: sources.events(made.json()["id"]))
    assert event["name"] == "sales.csv" and event["rows"] == 2 and event["error"] is None


def test_the_api_lists_refuses_and_stops(store, tmp_path):
    assert client.post("/sources/folder", json={"path": str(tmp_path / "nope")}).status_code == 422
    made = client.post("/sources/folder", json={"path": str(tmp_path)}).json()
    assert client.post("/sources/folder", json={"path": str(tmp_path)}).status_code == 409
    assert [s["id"] for s in client.get("/sources").json()["sources"]] == [made["id"]]
    assert client.get(f"/sources/{made['id']}/events").json() == {"events": []}
    assert client.delete(f"/sources/{made['id']}").json() == {"sources": []}
    assert client.get(f"/sources/{made['id']}/events").status_code == 404


def test_watching_resumes_after_a_restart(store, tmp_path):
    source = sources.add("folder", str(tmp_path))
    folder_watcher.restore()
    assert source["id"] in folder_watcher._observers
