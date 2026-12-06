import re
import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api import datasets
from backend.data import registry
from backend.db import sqlite
from backend.main import app

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"
client = TestClient(app, base_url="http://localhost")


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    return tmp_path


def upload(name, content):
    return client.post("/datasets/upload", files={"file": (name, content)})


def stored(store):
    return list((store / "uploads").glob("*"))


def test_upload_demo_csv(store):
    response = upload(CSV.name, CSV.read_bytes())

    assert response.status_code == 201
    body = response.json()
    assert re.fullmatch(r"[0-9a-f]{32}", body["dataset_id"])
    assert body["name"] == CSV.name
    assert body["schema"]["row_count"] == 50000
    assert len(body["schema"]["columns"]) == 11
    (saved,) = stored(store)
    assert saved.read_bytes() == CSV.read_bytes()
    assert registry.get(body["dataset_id"])["path"] == str(saved)


def test_preview_first_100_rows():
    dataset_id = upload(CSV.name, CSV.read_bytes()).json()["dataset_id"]

    response = client.get(f"/datasets/{dataset_id}/preview")

    assert response.status_code == 200
    header, first = CSV.read_text().splitlines()[:2]
    body = response.json()
    assert body["columns"] == header.split(",")
    assert len(body["rows"]) == 100
    assert body["rows"][0] == [value or None for value in first.split(",")]


def test_preview_keeps_nulls_and_dates_as_json(store):
    dataset_id = upload("a.json", b'[{"n": 1.5}, {"n": null}]').json()["dataset_id"]
    assert client.get(f"/datasets/{dataset_id}/preview").json() == {
        "columns": ["n"],
        "rows": [[1.5], [None]],
    }


def test_preview_unknown_id_404():
    assert client.get("/datasets/nope/preview").status_code == 404


def test_preview_of_deleted_file_404(store):
    dataset_id = upload("a.csv", b"a\n1\n").json()["dataset_id"]
    stored(store)[0].unlink()
    assert client.get(f"/datasets/{dataset_id}/preview").status_code == 404


def test_upload_rejects_unsupported_extension(store):
    response = upload("a.txt", b"a\n1\n")
    assert response.status_code == 415
    assert "CSV" in response.json()["detail"]
    assert stored(store) == []


@pytest.mark.parametrize("name", ["../../evil.csv", "..\\..\\evil.csv"])
def test_upload_strips_directories_from_name(store, name):
    response = upload(name, b"a\n1\n")
    assert response.json()["name"] == "evil.csv"
    assert stored(store)[0].resolve().is_relative_to(store.resolve())


@pytest.mark.parametrize("size", [2000, 2 * 1024 * 1024])
def test_upload_too_large(store, monkeypatch, size):
    monkeypatch.setattr(datasets, "MAX_UPLOAD_BYTES", 1000)
    response = upload("a.csv", b"a\n" + b"1\n" * (size // 2))
    assert response.status_code == 413
    assert stored(store) == []


def test_upload_without_file_400():
    assert client.post("/datasets/upload").status_code == 400


def test_unreadable_file_422_leaves_nothing(store):
    response = upload("bad.parquet", b"not parquet")
    assert response.status_code == 422
    assert response.json()["detail"].startswith("Could not read bad.parquet:")
    assert stored(store) == []


def test_upload_and_preview_make_no_network_calls(monkeypatch):
    def refuse(*args):
        raise AssertionError("network call")

    with TestClient(app, base_url="http://localhost") as offline:
        monkeypatch.setattr(socket.socket, "connect", refuse)
        response = offline.post("/datasets/upload", files={"file": ("a.csv", b"a\n1\n")})
        assert response.status_code == 201
        preview = offline.get(f"/datasets/{response.json()['dataset_id']}/preview")
        assert preview.status_code == 200
        monkeypatch.undo()


def test_one_dataset_is_described_by_its_id():
    made = upload("small.csv", b"a,b\n1,x\n2,y\n").json()
    got = client.get(f"/datasets/{made['dataset_id']}")
    assert got.status_code == 200 and got.json() == made
    assert client.get("/datasets/nope").status_code == 404
