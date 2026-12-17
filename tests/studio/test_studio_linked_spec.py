"""Studio v2, Week 15: the version 3 spec (tables and relationships, table-qualified fields), its migration from
version 2, the compatibility check of every table, and the check that a linked table does not repeat rows.
"""

import copy
from pathlib import Path

import pandas as pd
import pytest

from backend.data import registry
from backend.studio import compat, migrations
from backend.studio.powerbi import dax_map
from backend.studio.spec import SpecError, field_kinds, lookup_field, parse, used_tables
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
    save,
    spec_body,
)

SALES = [
    {"name": "sale_id", "type": "numeric"},
    {"name": "sale_date", "type": "datetime"},
    {"name": "customer_id", "type": "categorical"},
    {"name": "product_id", "type": "numeric"},
    {"name": "amount", "type": "numeric"},
    {"name": "quantity", "type": "numeric"},
]
CUSTOMERS = [
    {"name": "customer_id", "type": "categorical"},
    {"name": "customer_name", "type": "categorical"},
    {"name": "segment", "type": "categorical"},
    {"name": "country", "type": "categorical"},
    {"name": "age", "type": "numeric"},
]


def raw(**more) -> dict:
    body = {
        "spec_version": 3,
        "dataset": {"dataset_id": "s", "version": "v1", "columns": SALES},
        "tables": [
            {"alias": "customers", "dataset_id": "c", "version": "w1", "columns": CUSTOMERS}
        ],
        "relationships": [
            {"main_column": "customer_id", "table": "customers", "column": "customer_id"}
        ],
        "measures": [{"id": "revenue", "op": "sum", "field": "amount"}],
        "dimensions": [{"id": "d", "field": "customers.segment"}],
        "tiles": [{"id": "t", "kind": "bar", "measure": "revenue", "dimension": "d"}],
    }
    return {**body, **more}


def reasons(body: dict) -> str:
    with pytest.raises(SpecError) as caught:
        parse(body)
    return " ".join(caught.value.reasons)


# --- the spec ----------------------------------------------------------------------------------------


def test_a_linked_spec_reads_and_names_its_tables():
    spec = parse(raw())
    assert [t.alias for t in used_tables(spec)] == ["customers"]
    assert field_kinds(spec)["customers.segment"] == "categorical"
    assert field_kinds(spec)["amount"] == "numeric"
    table, column = lookup_field(spec, "customers.segment")
    assert (table.alias, column) == ("customers", "segment")
    assert lookup_field(spec, "amount") is None and lookup_field(spec, "customers.nothing") is None


def test_a_main_column_with_a_dot_is_not_taken_for_a_table():
    body = raw()
    body["dataset"]["columns"] = [*SALES, {"name": "customers.segment", "type": "categorical"}]
    assert lookup_field(parse(body), "customers.segment") is None  # the main column wins


def test_a_measure_cannot_use_a_linked_column():
    found = reasons(raw(measures=[{"id": "r", "op": "sum", "field": "customers.age"}]))
    assert "a column of a linked table" in found and "main dataset only" in found


def test_only_text_columns_of_a_linked_table_can_group_or_filter():
    assert "not a text category" in reasons(raw(dimensions=[{"id": "d", "field": "customers.age"}]))
    found = reasons(raw(filters=[{"id": "f", "field": "customers.age", "kind": "category"}]))
    assert "not a text category" in found or "not a category column" in found
    assert "not a date column" in reasons(
        raw(dimensions=[{"id": "d", "field": "customers.segment", "grain": "month"}], tiles=[])
    )


def test_relationships_must_name_real_columns_of_the_same_kind():
    bad = copy.deepcopy(raw())
    bad["relationships"][0]["main_column"] = "amount"
    assert "joins columns of different kinds" in reasons(bad)
    bad["relationships"][0]["main_column"] = "nothing"
    assert "which the main dataset does not have" in reasons(bad)
    bad["relationships"][0].update(main_column="customer_id", column="nothing")
    assert "which that table does not have" in reasons(bad)
    bad["relationships"][0].update(table="elsewhere", column="customer_id")
    assert "which is not linked" in reasons(bad)
    none = {**raw(), "relationships": []}
    assert "needs exactly one relationship" in reasons(none)


def test_table_names_are_plain_and_not_the_main_table():
    for alias in ("data", "Customers", "a b", "1x"):
        body = raw()
        body["tables"][0]["alias"] = alias
        body["relationships"][0]["table"] = alias
        body["dimensions"] = []
        body["tiles"] = []
        assert "not a table name Studio can use" in reasons(body), alias
    same = raw()
    same["tables"][0]["dataset_id"] = "s"
    assert "not linked to itself" in reasons(same)
    twice = raw()
    twice["tables"].append(copy.deepcopy(twice["tables"][0]))
    assert "Two tables are called 'customers'" in reasons(twice)


def test_a_version_2_spec_is_migrated_with_nothing_linked():
    old = {k: v for k, v in raw().items() if k not in ("tables", "relationships")}
    old["spec_version"] = 2
    old["dimensions"], old["tiles"] = [], []
    new = migrations.migrate(old)
    assert new["spec_version"] == 3 and new["tables"] == [] and new["relationships"] == []
    assert {
        k: v for k, v in new.items() if k not in ("tables", "relationships", "spec_version")
    } == {k: v for k, v in old.items() if k != "spec_version"}
    assert parse(old).tables == []
    assert "reads version 3" in reasons({**raw(), "spec_version": 4})


def test_a_spec_from_a_newer_studio_is_not_read():
    with pytest.raises(migrations.MigrationError):
        migrations.migrate({"spec_version": 4})


# --- compatibility of every table ----------------------------------------------------------------------


def test_the_main_table_is_checked_as_before_and_a_dashboard_with_no_links_has_no_table_report():
    spec = parse({**raw(), "tables": [], "relationships": [], "dimensions": [], "tiles": []})
    out = compat.check(spec, copy.deepcopy(SALES))
    assert out == {"state": "Compatible", "missing": [], "added": [], "retyped": []}


def test_a_changed_or_missing_lookup_column_is_reported_like_the_main_tables():
    spec = parse(raw())
    now = {"customers": (copy.deepcopy(CUSTOMERS), "w1")}
    assert compat.check(spec, SALES, now)["state"] == "Compatible"
    added = {"customers": ([*CUSTOMERS, {"name": "notes", "type": "categorical"}], "w1")}
    got = compat.check(spec, SALES, added)
    assert got["state"] == "Changed" and got["added"] == ["customers.notes"]
    unused = {"customers": ([c for c in CUSTOMERS if c["name"] != "age"], "w1")}
    assert compat.check(spec, SALES, unused)["state"] == "Changed"  # not used: still only Changed
    gone = {"customers": ([c for c in CUSTOMERS if c["name"] != "segment"], "w1")}
    got = compat.check(spec, SALES, gone)
    assert got["state"] == "Broken" and got["missing"] == ["customers.segment"]
    retyped = {
        "customers": (
            [{**c, "type": "numeric"} if c["name"] == "segment" else c for c in CUSTOMERS],
            "w1",
        )
    }
    got = compat.check(spec, SALES, retyped)
    assert got["state"] == "Broken" and got["retyped"] == ["customers.segment"]
    key_gone = {"customers": ([c for c in CUSTOMERS if c["name"] != "customer_id"], "w1")}
    assert compat.check(spec, SALES, key_gone)["missing"] == [
        "customers.customer_id"
    ]  # the join key


def test_a_new_lookup_version_marks_the_dashboard_changed_and_a_deleted_lookup_breaks_it():
    spec = parse(raw())
    new = compat.check(spec, SALES, {"customers": (copy.deepcopy(CUSTOMERS), "w2")})
    assert new["state"] == "Changed" and new["tables"][0]["version_changed"] is True
    gone = compat.check(spec, SALES, {"customers": None})
    assert gone["state"] == "Broken" and "customers.segment" in gone["missing"]


def test_the_main_key_of_a_used_link_must_still_be_there():
    spec = parse(raw())
    no_key = [c for c in SALES if c["name"] != "customer_id"]
    got = compat.check(spec, no_key, {"customers": (copy.deepcopy(CUSTOMERS), "w1")})
    assert got["state"] == "Broken" and "customer_id" in got["missing"]


# --- through the API -------------------------------------------------------------------------------------


def test_the_view_reports_every_table_and_a_broken_lookup_refuses_the_run(linked):
    accept_both(linked)
    board = save(linked, TILES, DIMENSIONS, FILTERS)
    view = linked["client"].get(f"{BASE}/dashboards/{board['id']}").json()
    assert view["compatibility"]["state"] == "Compatible"
    assert {t["alias"] for t in view["compatibility"]["tables"]} == {"customers_unique", "products"}
    record = registry.get(linked["ids"]["customers_unique"])
    schema = copy.deepcopy(record["schema"])
    schema["columns"] = [c for c in schema["columns"] if c["name"] != "segment"]
    registry.update_schema(record["id"], schema)
    view = linked["client"].get(f"{BASE}/dashboards/{board['id']}").json()
    assert view["compatibility"]["state"] == "Broken"
    assert "customers_unique.segment" in view["compatibility"]["missing"]
    refused = linked["client"].post(f"{BASE}/dashboards/{board['id']}/run", json={"state": {}})
    assert refused.status_code == 409 and "customers_unique.segment" in refused.text


def test_a_lookup_that_gets_a_duplicate_key_after_the_link_fails_the_row_check(linked):
    """The link was sound when accepted. The lookup file then changes and a key is on two rows: a join would
    count its sales twice. The totals are wrong, so the tile says so rather than showing them as checked.
    """
    accept_both(linked)
    board = save(linked, TILES, DIMENSIONS, FILTERS)
    before = finished(board)
    assert before["by_segment"]["level"] == "Verified"
    path = Path(registry.get(linked["ids"]["customers_unique"])["path"])
    frame = pd.read_parquet(path)
    twin = frame[frame["customer_id"] == "C0007"].assign(segment="Corporate")
    pd.concat([frame, twin], ignore_index=True).to_parquet(path)
    view = linked["client"].get(f"{BASE}/dashboards/{board['id']}").json()
    assert view["compatibility"]["state"] == "Changed"
    assert view["compatibility"]["tables"][0]["version_changed"] is True
    after = finished(board)
    for tile_id in ("total", "by_segment", "n_by_segment"):
        tile = after[tile_id]
        assert tile["level"] == "Check failed", tile_id
        failed = [c for c in tile["checks"] if not c["ok"]]
        assert [c["name"] for c in failed] == ["Linked tables keep every row once"], failed
    assert after["by_category"]["level"] in (
        "Check failed",
        "Verified",
    )  # joins only products: sound
    assert "6,000" in [c for c in after["total"]["checks"] if not c["ok"]][0]["detail"]


def test_a_stale_link_is_not_copied_into_a_new_dashboard(linked):
    accept(linked)
    path = Path(registry.get(linked["ids"]["customers_unique"])["path"])
    frame = pd.read_parquet(path)
    frame.assign(country="Elsewhere").to_parquet(path)  # a new version of the lookup
    created = linked["client"].post(f"{BASE}/dashboards", json={"dataset_id": linked["dataset_id"]})
    assert created.json()["spec"]["tables"] == []
    again = linked["client"].post(f"{BASE}/dashboards/{created.json()['id']}/links").json()
    assert again["skipped"] and "check it again" in again["skipped"][0]


def test_a_dashboard_keeps_its_links_when_the_decision_is_undone(linked):
    link = accept(linked)
    board = save(linked, [{"id": "total", "kind": "kpi", "measure": "revenue"}], DIMENSIONS[:1], [])
    assert [t["alias"] for t in board["spec"]["tables"]] == ["customers_unique"]
    removed = linked["client"].delete(f"{BASE}/relationships/{link['id']}")
    assert removed.status_code == 200
    again = linked["client"].get(f"{BASE}/dashboards/{board['id']}").json()
    assert [t["alias"] for t in again["spec"]["tables"]] == ["customers_unique"]  # its own copy
    tiles = finished(board)
    assert tiles["total"]["status"] == "done"


def test_a_linked_table_named_like_a_table_the_export_makes_is_blocked_with_the_reason():
    body = raw()
    body["tables"][0]["alias"] = "date"
    body["relationships"][0]["table"] = "date"
    body["dimensions"] = [{"id": "d", "field": "date.segment"}]
    with pytest.raises(dax_map.Unmapped) as caught:
        dax_map.check(parse(body))
    assert "'date' has the name of a table the export makes" in caught.value.reasons[0]
    dax_map.check(parse(raw()))  # an ordinary name passes


def test_accepting_the_data_as_it_is_now_renews_the_linked_tables_too(linked):
    accept(linked)
    board = save(linked, [{"id": "total", "kind": "kpi", "measure": "revenue"}], DIMENSIONS[:1], [])
    path = Path(registry.get(linked["ids"]["customers_unique"])["path"])
    pd.read_parquet(path).assign(notes="x").to_parquet(path)  # a new column in the lookup
    view = linked["client"].get(f"{BASE}/dashboards/{board['id']}").json()
    assert view["compatibility"]["state"] == "Changed"
    assert view["compatibility"]["tables"][0]["version_changed"] is True
    renewed = linked["client"].post(f"{BASE}/dashboards/{board['id']}/remap", json={"mapping": {}})
    assert renewed.status_code == 200, renewed.text
    assert renewed.json()["compatibility"]["state"] == "Compatible"
    table = renewed.json()["spec"]["tables"][0]
    assert table["version"] == registry.version_id(registry.get(linked["ids"]["customers_unique"]))
