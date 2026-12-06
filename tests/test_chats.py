import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app

client = TestClient(app, base_url="http://localhost")


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def chat(
    chat_id="abc12345", question="total revenue by region", finding="West leads.", updated=1.0
):
    return {
        "id": chat_id,
        "dataset": {"name": "sales.csv", "dataset_id": "d1"},
        "turns": [
            {"question": question, "finding": finding, "answer": {"charts": [{"figure": {}}]}}
        ],
        "updated": updated,
    }


def test_a_chat_is_saved_whole_and_read_back():
    assert client.put("/chats/abc12345", json=chat()).json() == {"saved": True}
    assert client.get("/chats/abc12345").json() == chat()  # charts included


def test_saving_again_replaces_it():
    client.put("/chats/abc12345", json=chat())
    client.put("/chats/abc12345", json=chat(finding="East leads.", updated=2.0))
    listed = client.get("/chats").json()["chats"]
    assert len(listed) == 1 and listed[0]["updated"] == 2.0
    assert client.get("/chats/abc12345").json()["turns"][0]["finding"] == "East leads."


def test_the_list_is_newest_first_with_a_summary():
    client.put("/chats/aaaaaaaa", json=chat("aaaaaaaa", updated=1.0))
    client.put("/chats/bbbbbbbb", json=chat("bbbbbbbb", question="outliers in units", updated=2.0))
    listed = client.get("/chats").json()["chats"]
    assert [c["id"] for c in listed] == ["bbbbbbbb", "aaaaaaaa"]
    assert listed[0] == {
        "id": "bbbbbbbb",
        "updated": 2.0,
        "title": "outliers in units",
        "source": "sales.csv",
        "questions": 1,
    }


def test_search_matches_questions_and_findings_and_treats_symbols_literally():
    client.put(
        "/chats/aaaaaaaa", json=chat("aaaaaaaa", question="total revenue", finding="West leads.")
    )
    client.put(
        "/chats/bbbbbbbb", json=chat("bbbbbbbb", question="outliers", finding="100% of rows")
    )
    ids = lambda q: [c["id"] for c in client.get("/chats", params={"q": q}).json()["chats"]]
    assert ids("REVENUE") == ["aaaaaaaa"]
    assert ids("west revenue") == ["aaaaaaaa"]  # every word must match
    assert ids("100%") == ["bbbbbbbb"] and ids("%") == ["bbbbbbbb"] and ids("_") == []
    assert ids("nothing here") == []


def test_delete_and_missing_and_bad_ids():
    client.put("/chats/abc12345", json=chat())
    assert client.delete("/chats/abc12345").json() == {"deleted": True}
    assert client.get("/chats/abc12345").status_code == 404
    assert client.get("/chats/bad id!").status_code in (404, 422)
    assert client.put("/chats/abc12345", json=chat("other-id-1")).status_code == 422
    assert client.put("/chats/abc12345", json={**chat(), "turns": []}).status_code == 422


def test_other_websites_cannot_write():
    refused = client.put("/chats/abc12345", json=chat(), headers={"Origin": "https://evil.example"})
    assert refused.status_code == 403
