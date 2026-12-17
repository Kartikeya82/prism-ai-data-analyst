"""Studio v2, Week 15 and Power BI: one table per linked dataset, a many-to-one relationship from the main
key to each lookup key, a calculated column on the main table that says Unknown where no lookup row matches,
every file passing Microsoft's pinned schemas, and a refusal (with a reason) for what Power BI would read
differently (capitals in keys or values). The model's data is joined here exactly as its relationships say,
and compared with what Studio shows. Opening the project in Power BI Desktop is the tester's, not this
file's: nothing here evaluates DAX."""

import io
import json
import re
import zipfile

import pandas as pd
import pytest

from backend.data import registry
from backend.studio.powerbi import package
from backend.studio.spec import parse
from tests.studio.helpers import BASE
from tests.studio.linked import (  # noqa: F401  (fixtures)
    DIMENSIONS,
    FILTERS,
    TILES,
    accept,
    accept_both,
    files,
    finished,
    linked,
    rows,
    save,
    upload,
)


def export(board: dict, **body):
    return board["client"].post(f"{BASE}/dashboards/{board['id']}/export/powerbi", json=body)


def unzip(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n) for n in z.namelist()}


@pytest.fixture
def board(linked):
    accept_both(linked)
    return save(linked, TILES, DIMENSIONS, FILTERS)


@pytest.fixture
def exported(board):
    got = export(board)
    assert got.status_code == 200, got.text
    return unzip(got.content)


def text(files: dict, suffix: str) -> str:
    (name,) = [n for n in files if n.endswith(suffix)]
    return files[name].decode("utf-8")


# --- the model ---------------------------------------------------------------------------------------


def test_each_linked_dataset_is_a_table_with_its_own_file(exported):
    assert {n for n in exported if n.startswith("data/")} == {
        "data/data.parquet",
        "data/customers_unique.parquet",
        "data/products.parquet",
    }
    model = text(exported, "model.tmdl")
    for table in ("data", "customers_unique", "products"):
        assert f"ref table {table}" in model
        assert any(n.endswith(f"tables/{table}.tmdl") for n in exported)
    lookup = text(exported, "tables/customers_unique.tmdl")
    assert 'File.Contents(DataFolder & "customers_unique.parquet")' in lookup
    assert "\tcolumn segment\n" in lookup and "sourceColumn: segment" in lookup


def test_relationships_are_many_to_one_from_the_main_key(exported):
    relations = text(exported, "relationships.tmdl")
    assert "fromColumn: data.customer_id" in relations
    assert "toColumn: customers_unique.customer_id" in relations
    assert (
        "fromColumn: data.product_id" in relations and "toColumn: products.product_id" in relations
    )
    assert "crossFilteringBehavior" not in relations  # the default: one side filters the many side
    assert "fromCardinality" not in relations and "toCardinality" not in relations  # many to one
    assert "isActive: false" not in relations
    assert "Date" not in relations  # no date is used, so there is no Date table to join


def test_the_date_relationship_and_the_links_live_together(linked):
    accept_both(linked)
    board = save(
        linked,
        [
            *TILES,
            {"id": "months", "kind": "line", "measure": "revenue", "dimension": "d_month"},
        ],
        [*DIMENSIONS, {"id": "d_month", "field": "sale_date", "grain": "month"}],
        FILTERS,
    )
    files = unzip(export(board).content)
    relations = text(files, "relationships.tmdl")
    assert "fromColumn: data.'sale_date (day)'" in relations and "toColumn: Date.Date" in relations
    assert relations.count("relationship ") == 3


def test_an_orphan_shows_as_unknown_through_a_calculated_column(exported):
    main = text(exported, "tables/data.tmdl")
    assert (
        "column 'customers_unique.segment' = COALESCE(RELATED('customers_unique'[segment]), \"Unknown\")"
        in main
    )
    assert (
        "column 'products.category' = COALESCE(RELATED('products'[category]), \"Unknown\")" in main
    )
    assert "column customer_id\n" in main  # the key stays a plain column of the data table


def test_visuals_and_slicers_use_the_calculated_columns(exported):
    visuals = "".join(v.decode() for n, v in exported.items() if n.endswith("visual.json"))
    assert '"Property": "customers_unique.segment"' in visuals
    assert '"Property": "products.category"' in visuals
    assert '"Entity": "customers_unique"' not in visuals  # nothing binds to the lookup's own column


def test_measures_stay_on_the_main_table(exported):
    main = text(exported, "tables/data.tmdl")
    assert "measure revenue = SUM('data'[amount])" in main
    assert "measure orders = COUNTROWS('data')" in main
    assert "measure" not in text(exported, "tables/customers_unique.tmdl")


def test_the_files_pass_the_published_schemas_and_the_model_check(board):
    spec = parse(board["saved"]["spec"])
    record = registry.get(board["dataset_id"])
    lookups = {t.alias: registry.get(t.dataset_id) for t in spec.tables}
    data = package.build(spec, record, "linked", lookups)  # raises ExportRefused if a file fails
    files = unzip(data)
    assert (
        package.validate({n: v.decode() for n, v in files.items() if not n.endswith(".parquet")})
        == []
    )


def test_a_link_the_dashboard_does_not_use_is_not_exported(linked):
    accept_both(linked)
    board = save(linked, [{"id": "total", "kind": "kpi", "measure": "revenue"}])
    assert len(board["spec"]["tables"]) == 2  # carried, available to pick from
    got = unzip(export(board).content)
    assert {n for n in got if n.startswith("data/")} == {"data/data.parquet"}
    assert not any("customers_unique" in n for n in got)


# --- the data, joined as the relationships say, equals Studio's numbers ------------------------------


def model_join(exported: dict) -> pd.DataFrame:
    """The data table with its calculated columns, worked out from the exported files and the declared
    relationships (RELATED is a many-to-one lookup; no match is blank, which the column turns into Unknown).
    """
    main = pd.read_parquet(io.BytesIO(exported["data/data.parquet"]))
    relations = text(exported, "relationships.tmdl")
    for source, alias, key in re.findall(
        r"fromColumn: data\.(\w+)\s+toColumn: (\w+)\.(\w+)", relations
    ):
        lookup = pd.read_parquet(io.BytesIO(exported[f"data/{alias}.parquet"]))
        assert lookup[key].is_unique  # a many-to-one needs a unique one side
        lookup = lookup[lookup[key].notna()].rename(columns=lambda c: f"{alias}.{c}")
        main = main.merge(lookup, how="left", left_on=source, right_on=f"{alias}.{key}")
    for field in re.findall(r"column '(\w+\.\w+)' = COALESCE", text(exported, "tables/data.tmdl")):
        main[field] = main[field].astype("string").fillna("Unknown")
    return main


def test_the_model_data_gives_studios_groups(board, exported):
    tiles = finished(board)
    frame = model_join(exported)
    assert len(frame) == 6000  # no row lost or repeated by the relationships
    for tile_id, field, measure in (
        ("by_segment", "customers_unique.segment", "amount"),
        ("by_category", "products.category", "amount"),
    ):
        got = frame.groupby(field)[measure].sum()
        want = rows(tiles[tile_id])
        assert set(got.index) == set(want)
        for key in want:
            assert got[key] == pytest.approx(want[key], rel=1e-9)
    counts = frame.groupby("customers_unique.segment").size()
    assert counts["Unknown"] == rows(tiles["n_by_segment"])["Unknown"] == 190


# --- what Power BI would read differently is refused, with the reason -------------------------------


def case_board():
    """Tiles, dimensions and filters on the segment of the table uploaded as customers_case."""
    return (
        [
            {"id": "total", "kind": "kpi", "measure": "revenue"},
            {"id": "by_segment", "kind": "bar", "measure": "revenue", "dimension": "d"},
        ],
        [{"id": "d", "field": "customers_case.segment"}],
        [{"id": "f", "field": "customers_case.segment", "kind": "category"}],
    )


def with_ids(linked, sales: pd.DataFrame, customers: pd.DataFrame) -> dict:
    ids = {
        "sales": upload(linked, "sales_case.parquet", sales),
        "customers_unique": upload(
            linked, "customers_case.parquet", customers
        ),  # linked by this key
    }
    return {**linked, "ids": ids, "dataset_id": ids["sales"]}


def test_values_that_differ_only_by_capitals_in_a_lookup_field_block_the_export(linked):
    customers = linked["frames"]["customers_unique"].copy()
    customers.loc[0, "segment"] = "consumer"  # 'Consumer' and 'consumer'
    both = with_ids(linked, linked["frames"]["sales"], customers)
    accept(both, "customers_unique")
    board = save(both, *case_board())
    got = export(board, dry_run=True)
    assert got.status_code == 409
    assert "customers_case.segment" in got.text and "capital letters" in got.text


def test_a_main_key_that_matches_only_when_capitals_are_ignored_blocks_the_export(linked):
    sales = linked["frames"]["sales"].copy()
    sales.loc[0, "customer_id"] = sales.loc[0, "customer_id"].lower()  # 'c0214' for 'C0214'
    both = with_ids(linked, sales, linked["frames"]["customers_unique"])
    accept(both, "customers_unique")
    board = save(both, *case_board())
    got = export(board, dry_run=True)
    assert got.status_code == 409 and "only when capital letters are ignored" in got.text
    assert "'c0214'" in got.text


def test_a_lookup_that_is_not_a_local_file_cannot_be_exported(board):
    spec = parse(board["saved"]["spec"])
    record = registry.get(board["dataset_id"])
    with pytest.raises(package.ExportRefused, match="not a file on this computer"):
        package.preflight(spec, record, {})


def test_a_dashboard_without_links_exports_what_it_did(linked):
    board = save(linked, [{"id": "total", "kind": "kpi", "measure": "revenue"}])
    got = export(board)
    assert got.status_code == 200
    names = unzip(got.content)
    assert {n for n in names if n.startswith("data/")} == {"data/data.parquet"}
    assert json.loads(names[[n for n in names if n.endswith(".pbip")][0]])["version"] == "1.0"
