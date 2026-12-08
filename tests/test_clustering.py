"""Clustering: tables with a known number of groups, the rules that pick columns and k, the
independent verifier, and the whole path through the API."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.analytics.ml import clustering
from backend.analytics.validation import verifier
from backend.data.schema import typed
from backend.db import sqlite
from backend.main import app
from orchestration.routing import route
from orchestration.tools import cluster_tools

client = TestClient(app, base_url="http://localhost")
SCHEMA = {"columns": [{"name": "a", "type": "numeric"}]}


def groups(sizes=(200, 150, 100), seed=0, apart=6.0):
    rng = np.random.default_rng(seed)
    centres = [(0, 0), (apart, apart), (-apart, apart)]
    rows = np.vstack([rng.normal(c, 1, (n, 2)) for n, c in zip(sizes, centres)])
    n = len(rows)
    return typed(
        pd.DataFrame(
            {
                "a": rows[:, 0],
                "b": rows[:, 1],
                "noise": rng.normal(size=n),
                "order_id": np.arange(1, n + 1),
                "region": ["x"] * n,
            }
        )
    )


def run(frame, columns=None):
    prepared = clustering.prepare(frame, columns)
    found = clustering.cluster(prepared)
    found.pop("_labels"), found.pop("_coords")
    return {
        **{
            k: prepared[k]
            for k in (
                "columns",
                "excluded",
                "n_rows",
                "n_used",
                "sampled",
                "n_dropped",
                "dropped_rows_warning",
            )
        },
        **found,
    }


def test_finds_the_groups_that_were_built():
    out = run(groups())
    assert out["k"] == 3 and out["quality"] in ("strong", "reasonable")
    assert [p["size"] for p in out["profiles"]] == [200, 150, 100]  # largest first
    assert out["columns"] == ["a", "b", "noise"]  # the id and the text column are left out


def test_random_noise_is_reported_as_weak():
    rng = np.random.default_rng(1)
    f = typed(pd.DataFrame(rng.normal(size=(300, 3)), columns=["x", "y", "z"]))
    out = run(f)
    assert out["quality"] == "weak" and out["silhouette"] < clustering.REASONABLE


def test_is_repeatable():
    assert run(groups())["scores"] == run(groups())["scores"]


def test_rows_with_gaps_are_dropped_and_counted():
    f = groups()
    f.loc[:9, "a"] = np.nan
    out = run(f)
    assert out["n_dropped"] == 10 and out["n_used"] == 440


def test_named_columns_and_refusals():
    out = run(groups(), ["a", "b", "region"])
    assert out["columns"] == ["a", "b"]
    assert {"column": "region", "reason": "not a number column"} in out["excluded"]
    with pytest.raises(ValueError, match="at least two"):
        run(groups(), ["a"])
    with pytest.raises(ValueError, match="no column named"):
        run(groups(), ["a", "zzz"])
    with pytest.raises(ValueError, match="too few"):
        run(groups((10, 5, 5)))


def test_large_tables_are_sampled():
    out = run(groups((2000, 1500, 1000)))
    assert out["sampled"] and out["n_used"] == clustering.MAX_ROWS and out["n_rows"] == 4500


def test_verifier_passes_and_catches_a_wrong_figure(monkeypatch):
    f = groups()
    monkeypatch.setattr(cluster_tools, "_load", lambda source: f)
    out = cluster_tools._cluster({}, None)
    assert out["validation"]["status"] == "pass" and out["validation"]["discrepancies"] == []
    assert [c["validation"]["status"] for c in out["charts"]] == ["pass", "pass"]
    bad = {**out, "profiles": [{**out["profiles"][0], "size": 999}, *out["profiles"][1:]]}
    verdict, _ = verifier.verify_clustering(f, bad)
    assert verdict["status"] == "fail"
    assert any(d["value"] == "Cluster 1.size" for d in verdict["discrepancies"])


def test_phrases_route():
    for phrase in (
        "find clusters in the data",
        "Segment the customers",
        "run k-means clustering",
        "cluster the dataset",
        "show me the clusters?",
    ):
        assert route(phrase, SCHEMA) == ("cluster_data", {}), phrase
    assert route("average a by region", SCHEMA) is None


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def test_through_the_api(store):
    f = groups()
    made = client.post(
        "/datasets/upload", files={"file": ("t.csv", f.to_csv(index=False).encode())}
    )
    session = client.post("/sessions", json={"dataset_id": made.json()["dataset_id"]}).json()[
        "session_id"
    ]
    body = client.post(f"/sessions/{session}/message", json={"message": "find clusters"}).json()
    assert body["tool"] == "cluster_data" and body["validation"] == "pass"
    assert body["finding_by_rule"] and "3 " in body["finding"] and "450" in body["finding"]
    assert (
        "k-means" in body["method_citation"] and "nearest cluster centre" in body["method_citation"]
    )
    assert [c["kind"] for c in body["charts"]] == ["clusters", "silhouette"]
    assert "KMeans" in body["code"]
    assert any(t.get("title") == "Cluster profiles (column means)" for t in body["tables"])
