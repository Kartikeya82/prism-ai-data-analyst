"""Shared by the Week 15 tests: the linked benchmark uploaded, its links accepted, and dashboards on it."""

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app
from benchmarks import studio_linked
from tests.studio.helpers import BASE, run

URL = f"{BASE}/relationships"


@pytest.fixture(scope="session")
def files(tmp_path_factory):
    return studio_linked.make(tmp_path_factory.mktemp("studio-linked-15"))


@pytest.fixture
def linked(files, tmp_path, monkeypatch):
    """The four benchmark tables uploaded to a temporary Prism store, with their frames."""
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    client = TestClient(app, base_url="http://localhost")
    found = {"client": client, "ids": {}, "frames": {}}
    for name, path in files.items():
        up = client.post("/datasets/upload", files={"file": (path.name, path.read_bytes())})
        assert up.status_code == 201, up.text
        found["ids"][name] = up.json()["dataset_id"]
        found["frames"][name] = pd.read_parquet(path)
    found["dataset_id"] = found["ids"]["sales"]
    return found


def end(linked, table: str, column: str) -> dict:
    return {"dataset_id": linked["ids"][table], "column": column}


def accept(linked, lookup: str = "customers_unique", key: str = "customer_id", main_key=None):
    """Accept the link sales.<key> -> <lookup>.<key>."""
    got = linked["client"].post(
        URL,
        json={
            "main": end(linked, "sales", main_key or key),
            "lookup": end(linked, lookup, key),
        },
    )
    assert got.status_code == 201, got.text
    return got.json()


def upload(linked, name: str, frame: pd.DataFrame) -> str:
    buffer = io.BytesIO()
    frame.to_parquet(buffer)
    got = linked["client"].post("/datasets/upload", files={"file": (name, buffer.getvalue())})
    assert got.status_code == 201, got.text
    return got.json()["dataset_id"]


def accept_both(linked):
    accept(linked, "customers_unique", "customer_id")
    accept(linked, "products", "product_id")


MEASURES = [
    {"id": "revenue", "op": "sum", "field": "amount"},
    {"id": "orders", "op": "count"},
    {"id": "buyers", "op": "distinct_count", "field": "customer_id"},
]


def spec_body(linked, tiles, dimensions=(), filters=(), measures=None, **extra) -> dict:
    """A version 3 spec on sales, with the tables and relationships copied from the accepted links."""
    created = linked["client"].post(f"{BASE}/dashboards", json={"dataset_id": linked["dataset_id"]})
    assert created.status_code == 201, created.text
    spec = created.json()["spec"]
    body = {
        "spec_version": 3,
        "dataset": spec["dataset"],
        "tables": spec["tables"],
        "relationships": spec["relationships"],
        "main_date": "sale_date",
        "measures": measures or MEASURES,
        "dimensions": list(dimensions),
        "filters": list(filters),
        "tiles": tiles,
        "layout": [],
        **extra,
    }
    return {"id": created.json()["id"], "body": body, "created": created.json()}


def save(linked, tiles, dimensions=(), filters=(), measures=None, **extra) -> dict:
    """A saved dashboard on sales, ready to run. Returns the dict `run` takes."""
    made = spec_body(linked, tiles, dimensions, filters, measures, **extra)
    saved = linked["client"].put(f"{BASE}/dashboards/{made['id']}", json=made["body"])
    assert saved.status_code == 200, saved.text
    return {**linked, "id": made["id"], "spec": saved.json()["spec"], "saved": saved.json()}


def finished(dashboard: dict, state: dict | None = None, engine: str | None = None) -> dict:
    """Run to the end; the tiles by id."""
    if engine is None:
        return run(dashboard, state)["tiles"]
    client = dashboard["client"]
    started = client.post(
        f"{BASE}/dashboards/{dashboard['id']}/run", json={"state": state or {}, "engine": engine}
    )
    assert started.status_code == 200, started.text
    import time

    deadline = time.time() + 300
    while time.time() < deadline:
        got = client.get(f"{BASE}/runs/{started.json()['run_id']}").json()
        if got["status"] != "running":
            return got["tiles"]
        time.sleep(0.3)
    raise AssertionError("the run did not finish")


def rows(tile: dict) -> dict:
    """{label: value} of a bar."""
    return {label: value for label, value in tile["rows"]}


def joined(linked) -> pd.DataFrame:
    """sales with customers_unique and products joined in pandas (the independent answer), columns
    named like Studio's fields."""
    sales = linked["frames"]["sales"].copy()
    for table, key in (("customers_unique", "customer_id"), ("products", "product_id")):
        look = linked["frames"][table].rename(columns=lambda c: f"{table}.{c}")
        left = sales[key].astype("string")
        look = look.assign(_k=look[f"{table}.{key}"].astype("string"))
        merged = sales.assign(_k=left).merge(look, how="left", on="_k")
        assert len(merged) == len(sales)
        sales = merged.drop(columns="_k")
    return sales


TILES = [
    {"id": "total", "kind": "kpi", "measure": "revenue", "title": "Revenue"},
    {"id": "by_segment", "kind": "bar", "measure": "revenue", "dimension": "d_segment"},
    {"id": "by_category", "kind": "bar", "measure": "revenue", "dimension": "d_category"},
    {"id": "n_by_segment", "kind": "bar", "measure": "orders", "dimension": "d_segment"},
]
DIMENSIONS = [
    {"id": "d_segment", "field": "customers_unique.segment"},
    {"id": "d_category", "field": "products.category"},
]
FILTERS = [
    {"id": "f_segment", "field": "customers_unique.segment", "kind": "category"},
    {"id": "f_category", "field": "products.category", "kind": "category"},
]
