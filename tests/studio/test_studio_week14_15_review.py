"""The independent review of Studio Weeks 14-15 (linked tables): one test per bug found, each failing before its
fix. See docs/studio-review-week14-15.md."""

from pathlib import Path

import pandas as pd
import pytest

from backend.data import registry
from backend.data.duckdb_runner import run_frame
from backend.data.schema import detect_schema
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


def test_a_big_parquet_file_read_from_disk_can_join_a_csv_lookup(files, tmp_path):
    """A Parquet file too big for memory is queried from disk, and its lookups were read with read_parquet: a CSV
    (or Excel or JSON) lookup failed every query ("No magic bytes found")."""
    from orchestration.tools import sql_tool

    csv = tmp_path / "customers.csv"
    pd.read_parquet(files["customers_unique"]).to_csv(csv, index=False)
    sql = (
        'SELECT COALESCE(CAST("c.segment" AS STRING), \'Unknown\') AS label, SUM("amount") AS v '
        'FROM data LEFT JOIN "c" ON "customer_id" = "c.customer_id" GROUP BY 1 ORDER BY label'
    )
    here = sql_tool.query_file(sql, str(files["sales"]), {"c": str(csv)})
    there = sql_tool.query_parquet_on_disk(sql, str(files["sales"]), 2**30, {"c": str(csv)})
    assert there["rows"] == here["rows"] and len(here["rows"]) == 4
    with pytest.raises(Exception):  # and the query still reads nothing else
        sql_tool.query_parquet_on_disk(
            f"SELECT COUNT(*) FROM read_csv('{csv.as_posix()}')",
            str(files["sales"]),
            2**30,
            {"c": str(csv)},
        )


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


def test_a_lookup_row_with_no_key_is_left_out_of_the_power_bi_file(linked):
    """Seen in Desktop 2.161.851.0: a lookup whose key column holds a blank never finishes loading (a blank is not
    allowed on the one side of a relationship). Studio never matches such a row, so the export leaves it out.
    """
    import io
    import zipfile

    customers = linked["frames"]["customers_unique"]
    extra = pd.DataFrame(
        {"customer_id": [None], "customer_name": ["x"], "segment": ["NoKey"], "country": ["x"]}
    )
    ids = upload(linked, "customers_nokey.parquet", pd.concat([customers, extra]))
    got = linked["client"].post(
        f"{BASE}/relationships",
        json={
            "main": end(linked, "sales", "customer_id"),
            "lookup": {"dataset_id": ids, "column": "customer_id"},
        },
    )
    assert got.status_code == 201, got.text
    board = save(
        linked,
        [{"id": "by", "kind": "bar", "measure": "revenue", "dimension": "d"}],
        [{"id": "d", "field": "customers_nokey.segment"}],
        [],
        MEASURES,
    )
    assert "NoKey" not in rows(finished(board)["by"])  # never matched in Studio
    got = linked["client"].post(f"{BASE}/dashboards/{board['id']}/export/powerbi", json={})
    assert got.status_code == 200, got.text
    with zipfile.ZipFile(io.BytesIO(got.content)) as z:
        lookup = pd.read_parquet(io.BytesIO(z.read("data/customers_nokey.parquet")))
    assert len(lookup) == len(customers) and lookup["customer_id"].notna().all()


def _linked_board(linked, sales: pd.DataFrame, customers: pd.DataFrame) -> dict:
    """A dashboard on `sales` grouped by the segment of a linked `customers`, uploaded fresh."""
    main = upload(linked, "sales_t.parquet", sales)
    look = upload(linked, "customers_t.parquet", customers)
    got = linked["client"].post(
        f"{BASE}/relationships",
        json={
            "main": {"dataset_id": main, "column": "customer_id"},
            "lookup": {"dataset_id": look, "column": "customer_id"},
        },
    )
    assert got.status_code == 201, got.text
    return save(
        {**linked, "dataset_id": main},
        [{"id": "by", "kind": "bar", "measure": "revenue", "dimension": "d"}],
        [{"id": "d", "field": "customers_t.segment"}],
        [],
        MEASURES,
    )


def _refused(board) -> str:
    got = board["client"].post(
        f"{BASE}/dashboards/{board['id']}/export/powerbi", json={"dry_run": True}
    )
    assert got.status_code == 409, got.text
    return got.text


def test_power_bi_ignores_spaces_at_the_end_so_such_values_block_the_export(linked):
    """Seen in Desktop 2.161.851.0: 'Consumer ' and 'Consumer' are one group there (Studio: two), and a lookup with
    the keys 'C0001' and 'C0001 ' never finishes loading. Only capitals were looked for."""
    sales, customers = linked["frames"]["sales"], linked["frames"]["customers_unique"]
    values = customers.copy()
    values.loc[values.index[:5], "segment"] = values["segment"].iloc[:5] + " "
    assert "spaces at the end" in _refused(_linked_board(linked, sales, values))
    keys = pd.concat([customers, customers.iloc[[0]].assign(customer_id="C0001 ")])
    assert "spaces at the end" in _refused(_linked_board(linked, sales, keys))
    loose = sales.copy()
    loose.loc[loose["customer_id"] == "C0002", "customer_id"] = "C0002 "  # Unknown in Studio
    assert "'C0002 '" in _refused(_linked_board(linked, loose, customers))


def test_a_main_text_column_with_spaces_at_the_end_blocks_the_export_too(tmp_path):
    """The same rule for the main table's own columns (Weeks 9-13 exports): only capitals were looked for."""
    from backend.studio.powerbi import package

    frame = pd.DataFrame({"region": ["North", "North ", "South"], "amount": [1.0, 2.0, 3.0]})
    spec = parse(
        {
            "spec_version": 3,
            "dataset": {
                "dataset_id": "s",
                "version": "v",
                "columns": [
                    {"name": "region", "type": "categorical"},
                    {"name": "amount", "type": "numeric"},
                ],
            },
            "measures": MEASURES,
            "dimensions": [{"id": "d", "field": "region"}],
            "tiles": [{"id": "t", "kind": "bar", "measure": "revenue", "dimension": "d"}],
        }
    )
    found = package.case_collisions(spec, frame)
    assert len(found) == 1 and "'North' / 'North '" in found[0]


def test_a_column_dropped_from_the_data_refuses_the_power_bi_export_with_a_reason(linked):
    """A column the dashboard does not use was dropped from a lookup (or the main file): the dashboard is
    Changed, not Broken, so the export went ahead and failed with a server error (KeyError) writing the rows.
    """
    accept_both(linked)
    board = save(
        linked,
        [{"id": "by", "kind": "bar", "measure": "revenue", "dimension": "d_segment"}],
        DIMENSIONS[:1],
        [],
        MEASURES,
    )
    url = f"{BASE}/dashboards/{board['id']}/export/powerbi"
    path = Path(registry.get(linked["ids"]["customers_unique"])["path"])
    pd.read_parquet(path).drop(columns=["country"]).to_parquet(path)
    got = linked["client"].post(url, json={})
    assert got.status_code == 409 and "'country'" in got.text and "customers_unique" in got.text
    main = Path(registry.get(linked["dataset_id"])["path"])
    pd.read_parquet(main).drop(columns=["quantity"]).to_parquet(main)
    got = linked["client"].post(url, json={})
    assert got.status_code == 409 and "'quantity'" in got.text
    for dataset_id, path in (
        (linked["ids"]["customers_unique"], path),
        (linked["dataset_id"], main),
    ):
        registry.update_schema(dataset_id, detect_schema(path))  # as a new version is registered
    renewed = linked["client"].post(f"{BASE}/dashboards/{board['id']}/remap", json={"mapping": {}})
    assert renewed.status_code == 200, renewed.text
    again = linked["client"].post(url, json={})  # after accepting the data as it is
    assert again.status_code == 200, again.text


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


def test_a_column_of_the_main_table_and_of_a_linked_table_with_the_same_name_asks_which(
    linked, monkeypatch
):
    """`country` is a column of the main table and of the linked customers table. A request that names it took
    the main column without asking (an exact name won); two linked tables with the same column did ask. The
    linked table's key is not offered at all: it holds the main key's values (or Unknown)."""
    from orchestration import studio_tools

    monkeypatch.setattr(
        studio_tools,
        "propose",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("model called")),
    )
    sales = upload(linked, "sales_ship.parquet", linked["frames"]["sales"].assign(country="Ship"))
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
    url = f"{BASE}/dashboards/{created['id']}/ask"
    asked = client.post(url, json={"request": "add a filter for country"}).json()
    assert asked["kind"] == "ask", asked
    assert [c["label"] for c in asked["choices"]] == ["country", "customers_unique.country"]
    keyed = client.post(url, json={"request": "add a filter for customer id"}).json()
    assert keyed["kind"] == "patch", keyed
    assert keyed["patch"][0]["value"]["field"] == "customer_id"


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
