"""Studio v2, Week 15: linked tables in a dashboard. A lookup is joined at query time (a LEFT JOIN on the accepted
many-to-one key), a row with no match is "Unknown", filters flow from the lookup to the main rows, and the
totals are the totals of the same tables joined into one in pandas (never double counted). Every number is
set against pandas on the joined frame; the clean and hard order datasets are the single-table checks, and
the linked benchmark (sales, customers, products) is the linked one.
"""

import pandas as pd
import pytest

from backend.studio import relationships as rel
from backend.studio.state import UNKNOWN
from tests.studio.helpers import BASE
from tests.studio.linked import (  # noqa: F401  (fixtures)
    DIMENSIONS,
    FILTERS,
    TILES,
    accept,
    accept_both,
    files,
    finished,
    joined,
    linked,
    rows,
    save,
    spec_body,
)


def expected_by(frame: pd.DataFrame, column: str, measure: str = "amount", how="sum") -> dict:
    labels = frame[column].astype("string").fillna(UNKNOWN)
    grouped = frame.groupby(labels)[measure]
    return {k: float(v) for k, v in (grouped.sum() if how == "sum" else grouped.size()).items()}


def close(got: dict, want: dict):
    assert set(got) == set(want), (sorted(got), sorted(want))
    for key in want:
        assert got[key] == pytest.approx(want[key], rel=1e-9, abs=1e-6), key


@pytest.fixture
def board(linked):
    accept_both(linked)
    return save(linked, TILES, DIMENSIONS, FILTERS)


# --- accepted links are copied into the spec ----------------------------------------------------------


def test_a_new_dashboard_carries_the_accepted_links(linked):
    accept_both(linked)
    made = spec_body(linked, [])
    spec = made["created"]["spec"]
    assert spec["spec_version"] == 3
    assert {t["alias"] for t in spec["tables"]} == {"customers_unique", "products"}
    assert {(r["main_column"], r["table"], r["column"]) for r in spec["relationships"]} == {
        ("customer_id", "customers_unique", "customer_id"),
        ("product_id", "products", "product_id"),
    }
    table = next(t for t in spec["tables"] if t["alias"] == "products")
    assert table["dataset_id"] == linked["ids"]["products"] and table["version"]
    assert {c["name"] for c in table["columns"]} == {
        "product_id",
        "product_name",
        "category",
        "unit_cost",
    }


def test_the_refused_link_is_not_copied(linked):
    refused = linked["client"].post(
        f"{BASE}/relationships",
        json={
            "main": {"dataset_id": linked["ids"]["sales"], "column": "customer_id"},
            "lookup": {"dataset_id": linked["ids"]["customers"], "column": "customer_id"},
        },
    )
    assert refused.status_code == 422 and "C0007" in refused.text  # the duplicate customer id
    assert spec_body(linked, [])["created"]["spec"]["tables"] == []


def test_links_accepted_after_the_dashboard_are_copied_on_request(linked):
    made = spec_body(linked, [])
    assert made["created"]["spec"]["tables"] == []
    accept(linked)
    got = linked["client"].post(f"{BASE}/dashboards/{made['id']}/links")
    assert got.status_code == 200, got.text
    assert [t["alias"] for t in got.json()["spec"]["tables"]] == ["customers_unique"]
    again = linked["client"].post(f"{BASE}/dashboards/{made['id']}/links").json()
    assert [t["alias"] for t in again["spec"]["tables"]] == ["customers_unique"]  # not twice


# --- totals: the same as the tables joined into one in pandas ---------------------------------------


def test_totals_with_a_lookup_dimension_equal_the_totals_without_it(board, linked):
    tiles = finished(board)
    assert all(t["status"] == "done" for t in tiles.values()), tiles
    total = float(linked["frames"]["sales"]["amount"].sum())
    assert tiles["total"]["value"] == pytest.approx(total)
    assert sum(rows(tiles["by_segment"]).values()) == pytest.approx(total)
    assert sum(rows(tiles["by_category"]).values()) == pytest.approx(total)
    assert sum(rows(tiles["n_by_segment"]).values()) == len(
        linked["frames"]["sales"]
    )  # no row twice


def test_each_group_equals_the_pandas_join(board, linked):
    tiles = finished(board)
    frame = joined(linked)
    close(rows(tiles["by_segment"]), expected_by(frame, "customers_unique.segment"))
    close(rows(tiles["by_category"]), expected_by(frame, "products.category"))
    close(
        rows(tiles["n_by_segment"]),
        expected_by(frame, "customers_unique.segment", "amount", "size"),
    )


def test_orphan_keys_show_as_unknown_and_are_counted(board, linked):
    tiles = finished(board)
    counted = rows(tiles["n_by_segment"])
    assert counted[UNKNOWN] == 150 + 40  # the unmatched customers and the rows with no customer
    assert rows(tiles["by_category"])[UNKNOWN] == pytest.approx(
        float(
            linked["frames"]["sales"]
            .loc[lambda f: f["product_id"].isin(range(901, 906)), "amount"]
            .sum()
        )
    )
    orphans = rel.check(
        {"dataset_id": linked["ids"]["sales"], "column": "customer_id"},
        {"dataset_id": linked["ids"]["customers_unique"], "column": "customer_id"},
    )["orphans"]
    assert counted[UNKNOWN] == orphans["unknown"]  # what the link check said


def test_a_linked_tile_reaches_verified(board):
    tiles = finished(board)
    for tile_id in ("total", "by_segment", "by_category", "n_by_segment"):
        assert tiles[tile_id]["level"] == "Verified", (tile_id, tiles[tile_id]["checks"])
        names = [c["name"] for c in tiles[tile_id]["checks"]]
        assert "Independent recount" in names and "Linked tables keep every row once" in names


# --- filters flow from the lookup to the main rows ------------------------------------------------


def state_with(filter_id: str, values: list[str]) -> dict:
    return {"filters": {filter_id: values}}


def test_a_lookup_filter_reaches_the_main_rows_it_names(board, linked):
    got = finished(board, state_with("f_segment", ["Consumer"]))
    sales, customers = linked["frames"]["sales"], linked["frames"]["customers_unique"]
    link = {
        "main": {"column": "customer_id"},
        "lookup": {"column": "customer_id"},
    }
    kept = rel.reached_rows(sales, customers, link, "segment", ["Consumer"])
    assert got["total"]["value"] == pytest.approx(float(sales.loc[kept, "amount"].sum()))
    assert rows(got["n_by_segment"]) == {"Consumer": int(kept.sum())}


def test_unknown_reaches_the_orphans(board, linked):
    got = finished(board, state_with("f_segment", [UNKNOWN]))
    sales, customers = linked["frames"]["sales"], linked["frames"]["customers_unique"]
    link = {"main": {"column": "customer_id"}, "lookup": {"column": "customer_id"}}
    kept = rel.reached_rows(sales, customers, link, "segment", [UNKNOWN])
    assert int(kept.sum()) == 190
    assert rows(got["n_by_segment"]) == {UNKNOWN: 190}
    assert got["total"]["value"] == pytest.approx(float(sales.loc[kept, "amount"].sum()))


def test_two_lookup_filters_together(board, linked):
    state = {
        "filters": {
            "f_segment": ["Corporate", UNKNOWN],
            "f_category": ["Books"],
        }
    }
    got = finished(board, state)
    frame = joined(linked)
    keep = (
        frame["customers_unique.segment"].isin(["Corporate"])
        | frame["customers_unique.segment"].isna()
    )
    keep &= frame["products.category"].isin(["Books"])
    assert got["total"]["value"] == pytest.approx(float(frame.loc[keep, "amount"].sum()))
    assert got["total"]["level"] == "Verified"


def test_a_filter_choice_list_has_unknown_and_the_lookup_values(board):
    got = board["client"].get(f"{BASE}/dashboards/{board['id']}/filters/f_segment/options").json()
    assert set(got["values"]) == {"Consumer", "Corporate", "Small Business", UNKNOWN}


# --- single-table dashboards are unchanged ------------------------------------------------------------


def test_a_dashboard_with_links_it_does_not_use_reads_only_the_main_table(linked):
    from backend.studio import semantics
    from backend.studio.spec import parse

    accept_both(linked)
    made = spec_body(
        linked,
        [{"id": "total", "kind": "kpi", "measure": "revenue"}],
    )
    spec = parse(made["body"])
    assert len(spec.tables) == 2 and semantics.used_tables(spec) == []
    assert "JOIN" not in semantics.tile_sql(spec, spec.tiles[0], [])
    assert semantics.source(spec) == "data"


def test_a_version_2_spec_without_tables_reads_and_runs_as_before(linked):
    from backend.studio import migrations
    from backend.studio.spec import parse

    made = spec_body(linked, [{"id": "total", "kind": "kpi", "measure": "revenue"}])
    old = {k: v for k, v in made["body"].items() if k not in ("tables", "relationships")}
    old["spec_version"] = 2
    assert migrations.migrate(old)["spec_version"] == 3
    spec = parse(old)
    assert spec.tables == [] and spec.relationships == []
    saved = linked["client"].put(f"{BASE}/dashboards/{made['id']}", json=old)
    assert saved.status_code == 200, saved.text
    tiles = finished({**linked, "id": made["id"]})
    assert tiles["total"]["value"] == pytest.approx(
        float(linked["frames"]["sales"]["amount"].sum())
    )
