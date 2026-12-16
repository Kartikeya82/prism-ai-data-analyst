"""Fixtures for the Studio tests: both benchmark datasets, uploaded to a temporary Prism store."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app
from benchmarks import studio_data
from tests.studio.helpers import BASE, full_spec


@pytest.fixture(scope="session")
def files(tmp_path_factory):
    clean, hard = studio_data.make(tmp_path_factory.mktemp("studio-data"))
    return {"clean": clean, "hard": hard}


@pytest.fixture(params=["clean", "hard"])
def studio(request, files, tmp_path, monkeypatch):
    """One dataset kind, uploaded, with the raw frame to compute independent answers from."""
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    client = TestClient(app, base_url="http://localhost")
    path = files[request.param]
    uploaded = client.post("/datasets/upload", files={"file": (path.name, path.read_bytes())})
    assert uploaded.status_code == 201, uploaded.text
    return {
        "client": client,
        "kind": request.param,
        "dataset_id": uploaded.json()["dataset_id"],
        "frame": pd.read_parquet(path),
    }


@pytest.fixture
def dashboard(studio):
    """A saved dashboard with the full spec. Returns the studio dict plus its id and spec."""
    client = studio["client"]
    created = client.post(f"{BASE}/dashboards", json={"dataset_id": studio["dataset_id"]})
    assert created.status_code == 201, created.text
    spec = full_spec(created.json()["spec"]["dataset"])
    saved = client.put(f"{BASE}/dashboards/{created.json()['id']}", json=spec)
    assert saved.status_code == 200, saved.text
    return {**studio, "id": created.json()["id"], "spec": spec}
