"""Helpers shared by the Studio tests."""

import time

BASE = "/api/studio"


def full_spec(dataset: dict) -> dict:
    """One KPI and one bar of the same measure, a region filter and an order-date filter."""
    return {
        "spec_version": 1,
        "dataset": dataset,
        "main_date": "order_date",
        "measures": [
            {"id": "revenue", "op": "sum", "field": "amount"},
            {"id": "orders", "op": "count"},
        ],
        "dimensions": [{"id": "by_region", "field": "region"}],
        "filters": [
            {"id": "region", "field": "region", "kind": "category"},
            {"id": "when", "field": "order_date", "kind": "date"},
        ],
        "tiles": [
            {"id": "total", "kind": "kpi", "measure": "revenue", "title": "Revenue"},
            {
                "id": "regions",
                "kind": "bar",
                "measure": "revenue",
                "dimension": "by_region",
                "title": "Revenue by region",
            },
            {"id": "count", "kind": "kpi", "measure": "orders", "title": "Orders"},
        ],
        "layout": [
            {"tile": "total", "x": 0, "y": 0, "w": 3, "h": 2},
            {"tile": "regions", "x": 3, "y": 0, "w": 6, "h": 4},
            {"tile": "count", "x": 0, "y": 2, "w": 3, "h": 2},
        ],
    }


def run(dashboard: dict, state: dict | None = None) -> dict:
    """Run the dashboard with a state and wait for every tile. Returns the finished run."""
    client = dashboard["client"]
    started = client.post(f"{BASE}/dashboards/{dashboard['id']}/run", json={"state": state or {}})
    assert started.status_code == 200, started.text
    deadline = time.time() + 180
    while time.time() < deadline:
        got = client.get(f"{BASE}/runs/{started.json()['run_id']}").json()
        if got["status"] != "running":
            return got
        time.sleep(0.2)
    raise AssertionError("the run did not finish")


def make_dashboard(studio: dict, tiles: list, measures: list, dimensions=(), **spec) -> dict:
    """A saved dashboard with exactly these parts. `spec` adds top-level settings (main_date...)."""
    client = studio["client"]
    created = client.post(f"{BASE}/dashboards", json={"dataset_id": studio["dataset_id"]})
    assert created.status_code == 201, created.text
    body = {
        "spec_version": 1,
        "dataset": created.json()["spec"]["dataset"],
        "measures": measures,
        "dimensions": list(dimensions),
        "filters": [{"id": "when", "field": "order_date", "kind": "date"}],
        "tiles": tiles,
        "layout": [],
        "main_date": "order_date",
        **spec,
    }
    saved = client.put(f"{BASE}/dashboards/{created.json()['id']}", json=body)
    assert saved.status_code == 200, saved.text
    return {**studio, "id": created.json()["id"], "spec": body}


def try_save(studio: dict, tiles: list, measures: list, dimensions=(), **spec):
    """Save a spec and return the response, for the refusals."""
    client = studio["client"]
    created = client.post(f"{BASE}/dashboards", json={"dataset_id": studio["dataset_id"]})
    body = {
        "spec_version": 1,
        "dataset": created.json()["spec"]["dataset"],
        "measures": measures,
        "dimensions": list(dimensions),
        "tiles": tiles,
        **spec,
    }
    return client.put(f"{BASE}/dashboards/{created.json()['id']}", json=body)


def kpi(tile_id: str, measure: str) -> dict:
    return {"id": tile_id, "kind": "kpi", "measure": measure, "title": tile_id}
