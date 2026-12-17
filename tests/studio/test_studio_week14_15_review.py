"""The independent review of Studio Weeks 14-15 (linked tables): one test per bug found, each failing before its
fix. See docs/studio-review-week14-15.md."""

from pathlib import Path

import pandas as pd
import pytest

from backend.data import registry
from backend.data.duckdb_runner import run_frame
from backend.engines import sql_subset
from backend.studio import links, semantics
from backend.studio.spec import SpecError, parse
from tests.studio.helpers import BASE
from tests.studio.linked import (  # noqa: F401  (fixtures)
    DIMENSIONS,
    FILTERS,
    accept,
    accept_both,
    end,
    files,
    finished,
    joined,
    linked,
    rows,
    save,
    upload,
)
from tests.studio.test_studio_linked_spec import raw

MEASURES = [{"id": "revenue", "op": "sum", "field": "amount"}]


# --- A: a linked table named like an SQL keyword -------------------------------------------------------


@pytest.mark.parametrize(
    "alias", ["order", "group", "select", "left", "check", "unique", "default"]
)
def test_a_lookup_named_like_an_sql_keyword_is_still_joined(alias):
    """A file called order.csv becomes the table `order`; written bare into the join, every query of the
    dashboard was a syntax error."""
    assert links.alias_for(f"{alias}.csv", set()) == alias  # such names are given out
    body = raw()
    body["tables"][0]["alias"] = alias
    body["relationships"][0]["table"] = alias
    body["dimensions"] = [{"id": "d", "field": f"{alias}.segment"}]
    spec = parse(body)
    sql = f"SELECT COUNT(*) AS n FROM {semantics.source(spec)}"
    main = pd.DataFrame({"customer_id": ["C1", "C2"], "amount": [1.0, 2.0]})
    look = pd.DataFrame({"customer_id": ["C1"], "segment": ["x"]})
    assert run_frame(sql, main, {alias: look}).iloc[0, 0] == 2
    sql_subset.check(sql, set(), frozenset([alias]))  # and Spark may run it


def test_a_dashboard_on_a_lookup_file_called_order_runs(linked):
    frame = linked["frames"]["customers_unique"]
    order = upload(linked, "order.parquet", frame)
    got = linked["client"].post(
        f"{BASE}/relationships",
        json={
            "main": end(linked, "sales", "customer_id"),
            "lookup": {"dataset_id": order, "column": "customer_id"},
        },
    )
    assert got.status_code == 201, got.text
    board = save(
        linked,
        [{"id": "by", "kind": "bar", "measure": "revenue", "dimension": "d"}],
        [{"id": "d", "field": "order.segment"}],
        [],
        MEASURES,
    )
    tile = finished(board)["by"]
    assert tile["status"] == "done", tile.get("error")
    want = joined(linked)["customers_unique.segment"].astype("string").fillna("Unknown")
    expected = joined(linked).groupby(want)["amount"].sum()
    for label, value in rows(tile).items():
        assert value == pytest.approx(expected[label])


# --- B: a lookup that gains a duplicate key after the link is accepted is exported -----------------------


def test_a_lookup_key_on_two_rows_blocks_the_power_bi_export(linked):
    """The README of the export says a lookup that holds a key twice blocks it, but only keys that differ by
    capitals were looked for: the export was allowed, and Power BI refuses to load such a model."""
    accept_both(linked)
    board = save(
        linked,
        [{"id": "by", "kind": "bar", "measure": "revenue", "dimension": "d_segment"}],
        DIMENSIONS,
        FILTERS,
        MEASURES,
    )
    path = Path(registry.get(linked["ids"]["customers_unique"])["path"])
    frame = pd.read_parquet(path)
    twin = frame[frame["customer_id"] == "C0007"].assign(segment="Corporate")
    pd.concat([frame, twin], ignore_index=True).to_parquet(path)
    got = linked["client"].post(
        f"{BASE}/dashboards/{board['id']}/export/powerbi", json={"dry_run": True}
    )
    assert got.status_code == 409, got.text
    assert "C0007" in got.text and "more than once" in got.text


# --- C: a main column named like a linked field ---------------------------------------------------------


def test_a_main_column_named_like_a_linked_field_does_not_make_the_query_ambiguous(linked):
    """The main column `customers_unique.segment` wins over the linked field of that name, as designed; but when
    another field of the same table was used the join brought in a second column of that name, and DuckDB
    refused every query that named it ("Ambiguous reference")."""
    frame = linked["frames"]["sales"].assign(**{"customers_unique.segment": "MAIN"})
    sales = upload(linked, "sales2.parquet", frame)
    client = linked["client"]
    got = client.post(
        f"{BASE}/relationships",
        json={
            "main": {"dataset_id": sales, "column": "customer_id"},
            "lookup": end(linked, "customers_unique", "customer_id"),
        },
    )
    assert got.status_code == 201, got.text
    created = client.post(f"{BASE}/dashboards", json={"dataset_id": sales}).json()
    alias = created["spec"]["tables"][0]["alias"]
    body = {
        **created["spec"],
        "measures": MEASURES,
        "dimensions": [
            {"id": "a", "field": "customers_unique.segment"},
            {"id": "b", "field": f"{alias}.country"},
        ],
        "filters": [],
        "tiles": [
            {"id": "main", "kind": "bar", "measure": "revenue", "dimension": "a"},
            {"id": "linked", "kind": "bar", "measure": "revenue", "dimension": "b"},
        ],
        "layout": [],
    }
    saved = client.put(f"{BASE}/dashboards/{created['id']}", json=body)
    assert saved.status_code == 200, saved.text
    tiles = finished({"client": client, "id": created["id"]})
    assert tiles["main"]["status"] == "done", tiles["main"].get("error")
    assert rows(tiles["main"]) == {"MAIN": pytest.approx(frame["amount"].sum())}
    assert tiles["linked"]["status"] == "done"


def test_a_spec_that_joins_a_table_whose_field_names_a_main_column_is_refused():
    body = raw()
    body["dataset"]["columns"] = [
        *body["dataset"]["columns"],
        {"name": "customers.segment", "type": "categorical"},
    ]
    body["dimensions"] = [{"id": "d", "field": "customers.country"}]  # joins customers
    with pytest.raises(SpecError) as caught:
        parse(body)
    assert "customers.segment" in " ".join(caught.value.reasons)
