"""Studio v2, Week 14: relationships between datasets. Suggested from matching names and key uniqueness,
many-to-one only, a link that would double-count is refused with the duplicate keys, rows with no match
are counted and show as "Unknown" so that totals still add up. The linked benchmark is used here (not the
clean and hard orders); every number is set against pandas (benchmarks/studio_linked/expected.py).
"""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.data import registry
from backend.db import sqlite
from backend.main import app
from backend.studio import relationships as rel
from benchmarks import studio_linked
from benchmarks.studio_linked import expected
from tests.studio.helpers import BASE

URL = f"{BASE}/relationships"


@pytest.fixture(scope="session")
def files(tmp_path_factory):
    return studio_linked.make(tmp_path_factory.mktemp("studio-linked"))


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
    return found


def end(linked, table: str, column: str) -> dict:
    return {"dataset_id": linked["ids"][table], "column": column}


def customer_link(linked, lookup: str = "customers_unique") -> dict:
    return {
        "main": end(linked, "sales", "customer_id"),
        "lookup": end(linked, lookup, "customer_id"),
    }


def product_link(linked) -> dict:
    return {
        "main": end(linked, "sales", "product_id"),
        "lookup": end(linked, "products", "product_id"),
    }


def check(linked, link: dict, **extra) -> dict:
    got = linked["client"].post(f"{URL}/check", json={**link, **extra})
    assert got.status_code == 200, got.text
    return got.json()


# --- the benchmark itself: faults are where the docstring says -----------------------------------


def test_the_benchmark_has_the_faults_it_claims(linked):
    sales, customers, products = (linked["frames"][n] for n in ("sales", "customers", "products"))
    assert expected.duplicate_keys(customers, "customer_id") == {studio_linked.DUPLICATE_ID: 2}
    c = expected.orphans(sales, customers, "customer_id", "customer_id")
    assert (c["unmatched_key_rows"], len(c["orphan_keys"]), c["missing_key"]) == (150, 20, 40)
    p = expected.orphans(sales, products, "product_id", "product_id")
    assert (p["unmatched_key_rows"], len(p["orphan_keys"]), p["missing_key"]) == (90, 5, 0)
    assert len(customers) == 501 and customers["customer_id"].nunique() == 500


# --- suggestions: matching names, key uniqueness ---------------------------------------------------


def suggest(linked, candidates=None) -> list[dict]:
    body = {"main_dataset_id": linked["ids"]["sales"]}
    if candidates is not None:
        body["lookup_dataset_ids"] = [linked["ids"][c] for c in candidates]
    got = linked["client"].post(f"{URL}/suggest", json=body)
    assert got.status_code == 200, got.text
    return got.json()["suggestions"]


def pairs(found: list[dict]) -> set[tuple[str, str, str]]:
    return {(s["main"]["column"], s["lookup"]["dataset_id"], s["lookup"]["column"]) for s in found}


def test_links_are_suggested_from_matching_names_and_unique_keys(linked):
    ids = linked["ids"]
    found = suggest(linked, ["customers_unique", "products"])
    assert pairs(found) == {
        ("customer_id", ids["customers_unique"], "customer_id"),
        ("product_id", ids["products"], "product_id"),
    }
    assert all(s["decision"] == "proposed" and s["check"]["ok"] for s in found)
    assert {s["check"]["cardinality"] for s in found} == {"many_to_one"}


def test_without_a_list_every_other_dataset_is_a_candidate_and_the_main_one_is_not(linked):
    found = suggest(linked)
    assert linked["ids"]["sales"] not in {s["lookup"]["dataset_id"] for s in found}
    assert ("product_id", linked["ids"]["products"], "product_id") in pairs(found)


def test_a_name_that_matches_but_is_not_a_key_is_not_suggested(linked, tmp_path):
    # `country` is in customers and in a second table where it repeats: a shared label, not a key.
    other = tmp_path / "countries.parquet"
    pd.DataFrame(
        {"country": ["Germany", "Germany", "France", "France"], "x": [1, 2, 3, 4]}
    ).to_parquet(other)
    up = linked["client"].post("/datasets/upload", files={"file": (other.name, other.read_bytes())})
    linked["ids"]["countries"] = up.json()["dataset_id"]
    body = {
        "main_dataset_id": linked["ids"]["customers_unique"],
        "lookup_dataset_ids": [linked["ids"]["countries"]],
    }
    assert linked["client"].post(f"{URL}/suggest", json=body).json()["suggestions"] == []


def test_a_name_that_matches_with_no_key_in_common_is_not_suggested(linked, tmp_path):
    other = tmp_path / "elsewhere.parquet"
    pd.DataFrame({"customer_id": [f"Z{n}" for n in range(50)], "tier": ["a"] * 50}).to_parquet(
        other
    )
    up = linked["client"].post("/datasets/upload", files={"file": (other.name, other.read_bytes())})
    ids = linked["ids"]
    body = {"main_dataset_id": ids["sales"], "lookup_dataset_ids": [up.json()["dataset_id"]]}
    assert linked["client"].post(f"{URL}/suggest", json=body).json()["suggestions"] == []


def test_the_table_with_the_duplicate_customer_is_still_shown_but_refused(linked):
    found = suggest(linked, ["customers"])
    assert len(found) == 1 and found[0]["check"]["ok"] is False
    assert found[0]["check"]["duplicates"]["keys"] == [{"key": "C0007", "rows": 2}]


# --- many-to-one only -----------------------------------------------------------------------------


def test_many_sales_to_one_customer_is_accepted_as_many_to_one(linked):
    got = check(linked, customer_link(linked))
    assert got["ok"] and got["cardinality"] == "many_to_one" and got["reasons"] == []
    assert (
        got["main"]["rows"] == 6000
        and got["lookup"]["rows"] == 500
        and got["lookup"]["distinct"] == 500
    )
    assert got["main"]["distinct"] > 400  # many sales rows share a customer


def test_the_other_way_round_is_one_to_many_and_refused(linked):
    # Customers as the main table and sales as the lookup: one customer to many sales rows.
    back = {
        "main": end(linked, "customers_unique", "customer_id"),
        "lookup": end(linked, "sales", "customer_id"),
    }
    got = check(linked, back)
    assert got["ok"] is False and got["cardinality"] is None
    assert got["duplicates"]["total"] > 100
    assert "many-to-one" in " ".join(got["reasons"])


def test_a_lookup_that_is_unique_on_both_sides_is_one_to_one_and_accepted(linked, files):
    copy = linked["client"].post(
        "/datasets/upload", files={"file": ("twin.parquet", files["customers_unique"].read_bytes())}
    )
    got = check(
        linked,
        {
            "main": end(linked, "customers_unique", "customer_id"),
            "lookup": {"dataset_id": copy.json()["dataset_id"], "column": "customer_id"},
        },
    )
    assert got["ok"] is True and got["cardinality"] == "one_to_one"


def test_a_dataset_is_not_linked_to_itself(linked):
    got = check(
        linked,
        {
            "main": end(linked, "customers_unique", "customer_id"),
            "lookup": end(linked, "customers_unique", "customer_id"),
        },
    )
    assert got["ok"] is False and "itself" in got["reasons"][0]


def test_many_to_many_is_refused(linked, tmp_path):
    both = tmp_path / "both.parquet"
    pd.DataFrame(
        {"customer_id": ["C0001", "C0001", "C0002", "C0002", "C0003"], "n": range(5)}
    ).to_parquet(both)
    up = linked["client"].post("/datasets/upload", files={"file": (both.name, both.read_bytes())})
    got = check(
        linked,
        {
            "main": end(linked, "sales", "customer_id"),
            "lookup": {"dataset_id": up.json()["dataset_id"], "column": "customer_id"},
        },
    )
    assert got["ok"] is False and {k["key"] for k in got["duplicates"]["keys"]} == {
        "C0001",
        "C0002",
    }


# --- double-counting links are refused, listing the duplicate keys -------------------------------


def test_the_duplicate_customer_id_is_caught_and_the_link_is_refused(linked):
    got = check(linked, customer_link(linked, "customers"))
    assert got["ok"] is False
    assert got["duplicates"] == {
        "keys": [{"key": "C0007", "rows": 2}],
        "total": 1,
        "more": 0,
        "at_least": False,
    }
    assert any("C0007" in reason for reason in got["reasons"])
    assert got["orphans"] is None  # nothing is counted on a link that cannot hold


def test_accepting_the_link_to_the_duplicate_is_refused_and_nothing_is_saved(linked):
    got = linked["client"].post(URL, json=customer_link(linked, "customers"))
    assert got.status_code == 422
    assert "C0007" in got.json()["detail"] and got.json()["check"]["duplicates"]["total"] == 1
    listed = linked["client"].get(URL, params={"dataset_id": linked["ids"]["sales"]}).json()
    assert listed["relationships"] == []


def test_the_duplicate_list_is_capped_and_says_how_many_more(linked, tmp_path):
    keys = [f"K{n:03d}" for n in range(30)]
    many = tmp_path / "many.parquet"
    pd.DataFrame({"customer_id": keys * 2, "v": range(60)}).to_parquet(many)
    up = linked["client"].post("/datasets/upload", files={"file": (many.name, many.read_bytes())})
    got = check(
        linked,
        {
            "main": end(linked, "sales", "customer_id"),
            "lookup": {"dataset_id": up.json()["dataset_id"], "column": "customer_id"},
        },
    )
    assert got["ok"] is False
    assert len(got["duplicates"]["keys"]) == rel.LISTED == 20
    assert got["duplicates"]["total"] == 30 and got["duplicates"]["more"] == 10
    assert "25 more" in " ".join(got["reasons"])


# --- orphan keys: counted, shown as Unknown, totals add up ----------------------------------------


def test_orphan_customers_are_counted_like_pandas_does(linked):
    want = expected.orphans(
        linked["frames"]["sales"],
        linked["frames"]["customers_unique"],
        "customer_id",
        "customer_id",
    )
    got = check(linked, customer_link(linked))["orphans"]
    assert (
        (got["total"], got["matched"], got["unknown"])
        == (want["total"], want["matched"], want["unknown"])
        == (6000, 5810, 190)
    )
    assert got["missing_key"] == want["missing_key"] == 40
    assert got["unmatched_key_rows"] == want["unmatched_key_rows"] == 150
    assert got["key_total"] == 20 and got["more"] == 0
    assert {k["key"]: k["rows"] for k in got["keys"]} == want["rows_per_orphan_key"]
    assert sum(k["rows"] for k in got["keys"]) == 150


def test_orphan_products_are_counted_and_listed_with_their_rows(linked):
    want = expected.orphans(
        linked["frames"]["sales"], linked["frames"]["products"], "product_id", "product_id"
    )
    got = check(linked, product_link(linked))["orphans"]
    assert got["unknown"] == want["unknown"] == 90 and got["missing_key"] == 0
    assert {k["key"]: k["rows"] for k in got["keys"]} == want["rows_per_orphan_key"]
    assert got["shown_as"] == "Unknown"


def test_the_orphan_list_is_capped_too(linked, tmp_path):
    main = tmp_path / "strangers.parquet"
    pd.DataFrame({"customer_id": [f"K{n:03d}" for n in range(30)], "v": range(30)}).to_parquet(main)
    up = linked["client"].post("/datasets/upload", files={"file": (main.name, main.read_bytes())})
    link = {
        "main": {"dataset_id": up.json()["dataset_id"], "column": "customer_id"},
        "lookup": end(linked, "customers_unique", "customer_id"),
    }
    got = check(linked, link)["orphans"]
    assert (got["key_total"], len(got["keys"]), got["more"], got["unknown"]) == (30, 20, 10, 30)


def test_unknown_plus_matched_is_the_total_for_rows_and_for_a_measure(linked):
    for link, lookup, key in (
        (customer_link(linked), "customers_unique", "customer_id"),
        (product_link(linked), "products", "product_id"),
    ):
        got = check(linked, link, measure="amount")
        sales = linked["frames"]["sales"]
        assert got["orphans"]["adds_up"] is True
        assert (
            got["orphans"]["matched"] + got["orphans"]["unknown"]
            == got["orphans"]["total"]
            == len(sales)
        )
        want = expected.totals(sales, linked["frames"][lookup], key, key, "amount")
        for part in ("total", "matched", "unknown"):
            assert got["totals"][part] == pytest.approx(want[part], rel=1e-9), part
        assert got["totals"]["adds_up"] is True
        assert got["totals"]["measure"] == "amount"


def test_a_measure_that_is_not_a_number_is_refused(linked):
    got = linked["client"].post(
        f"{URL}/check", json={**customer_link(linked), "measure": "sale_date"}
    )
    assert got.status_code == 422


# --- refusals of a link that cannot be read --------------------------------------------------------


def test_a_link_between_different_kinds_of_column_is_refused(linked):
    got = check(
        linked,
        {
            "main": end(linked, "sales", "customer_id"),
            "lookup": end(linked, "products", "product_id"),
        },
    )
    assert got["ok"] is False and "different kinds" in " ".join(got["reasons"])


def test_a_date_or_amount_column_cannot_be_a_key(linked):
    got = check(
        linked,
        {"main": end(linked, "sales", "sale_date"), "lookup": end(linked, "sales", "sale_date")},
    )
    assert got["ok"] is False
    got = check(
        linked,
        {"main": end(linked, "sales", "amount"), "lookup": end(linked, "products", "unit_cost")},
    )
    assert got["ok"] is False and "text or whole numbers" in " ".join(got["reasons"])


def test_an_unknown_dataset_or_column_is_refused(linked):
    missing = linked["client"].post(
        f"{URL}/check",
        json={
            "main": {"dataset_id": "nope", "column": "a"},
            "lookup": end(linked, "products", "product_id"),
        },
    )
    assert missing.status_code == 404
    column = linked["client"].post(
        f"{URL}/check",
        json={
            "main": end(linked, "sales", "nope"),
            "lookup": end(linked, "products", "product_id"),
        },
    )
    assert column.status_code == 422 and "nope" in column.json()["detail"]


# --- deciding: accept, reject, remove; the record survives -----------------------------------------


def test_accepting_a_sound_link_saves_it_with_the_versions_it_was_checked_on(linked):
    client = linked["client"]
    made = client.post(URL, json=customer_link(linked))
    assert made.status_code == 201, made.text
    record = made.json()
    assert record["status"] == "accepted" and record["cardinality"] == "many_to_one"
    assert record["filters"] == "lookup_to_main"
    sales = registry.get(linked["ids"]["sales"])
    assert record["main"]["version"] == registry.version_id(sales)
    assert record["orphans"]["unknown"] == 190 and record["stale"] is False
    listed = client.get(URL, params={"dataset_id": linked["ids"]["sales"]}).json()["relationships"]
    assert [r["id"] for r in listed] == [record["id"]]
    again = client.get(URL, params={"dataset_id": linked["ids"]["customers_unique"]}).json()[
        "relationships"
    ]
    assert [r["id"] for r in again] == [record["id"]]  # found from either end
    # asking again does not make a second one
    twice = client.post(URL, json=customer_link(linked))
    assert twice.json()["id"] == record["id"]
    assert len(client.get(URL).json()["relationships"]) == 1


def test_a_decided_link_is_shown_as_such_in_the_suggestions(linked):
    client = linked["client"]
    client.post(URL, json=customer_link(linked))
    client.post(f"{URL}/reject", json=product_link(linked))
    found = {
        s["lookup"]["column"]: s["decision"]
        for s in suggest(linked, ["customers_unique", "products"])
    }
    assert found == {"customer_id": "accepted", "product_id": "rejected"}


def test_a_rejected_link_is_remembered_and_can_be_accepted_later(linked):
    client = linked["client"]
    rejected = client.post(f"{URL}/reject", json=product_link(linked))
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    accepted = client.post(URL, json=product_link(linked))
    assert accepted.status_code == 201 and accepted.json()["status"] == "accepted"
    assert accepted.json()["id"] == rejected.json()["id"]


def test_removing_a_decision_makes_the_link_a_proposal_again(linked):
    client = linked["client"]
    made = client.post(URL, json=product_link(linked)).json()
    assert client.delete(f"{URL}/{made['id']}").status_code == 200
    assert client.get(URL).json()["relationships"] == []
    assert client.delete(f"{URL}/{made['id']}").status_code == 404
    assert {s["decision"] for s in suggest(linked, ["products"])} == {"proposed"}


def test_a_link_goes_stale_when_a_dataset_changes(linked):
    client = linked["client"]
    made = client.post(URL, json=product_link(linked)).json()
    path = registry.get(linked["ids"]["products"])["path"]
    linked["frames"]["products"].iloc[:50].to_parquet(
        path, index=False
    )  # the lookup file is replaced
    got = client.get(URL).json()["relationships"][0]
    assert (
        got["id"] == made["id"]
        and got["stale"] is True
        and got["lookup"]["version"] != got["lookup"]["current_version"]
    )


# --- the pure rules --------------------------------------------------------------------------------


def accepted(main="sales", lookup="customers_unique") -> dict:
    return {
        "id": "r1", "status": "accepted", "cardinality": "many_to_one",
        "main": {"dataset_id": main, "column": "customer_id"},
        "lookup": {"dataset_id": lookup, "column": "customer_id"},
    }  # fmt: skip


def test_filters_flow_from_the_lookup_to_the_main_table_only():
    links = [accepted()]
    assert rel.filters_flow(links, "customers_unique", "sales") is True
    assert rel.filters_flow(links, "sales", "customers_unique") is False
    assert rel.filters_flow(links, "sales", "elsewhere") is False
    assert (
        rel.filters_flow([{**accepted(), "status": "rejected"}], "customers_unique", "sales")
        is False
    )


def test_the_lookup_columns_that_can_filter_the_main_table(linked):
    schemas = {
        "customers_unique": [
            {"name": "customer_id", "type": "categorical"},
            {"name": "segment", "type": "categorical"},
        ],
        "products": [{"name": "category", "type": "categorical"}],
    }
    links = [accepted(), {**accepted(lookup="products"), "id": "r2", "status": "rejected"}]
    assert rel.filtering_columns(links, "sales", schemas) == {
        "customers_unique": ["customer_id", "segment"]
    }
    assert (
        rel.filtering_columns(links, "customers_unique", schemas) == {}
    )  # a lookup is not filtered by the main table


def test_a_filter_on_the_lookup_reaches_the_main_rows_that_match_and_unknown_reaches_the_orphans(
    linked,
):
    sales, customers = linked["frames"]["sales"], linked["frames"]["customers_unique"]
    link = {"main": {"column": "customer_id"}, "lookup": {"column": "customer_id"}}
    value = customers["segment"].iloc[0]
    mask = rel.reached_rows(sales, customers, link, "segment", [value])
    ids = set(customers.loc[customers["segment"] == value, "customer_id"])
    assert mask.sum() == sales["customer_id"].isin(ids).sum() > 0
    assert not mask[
        sales["customer_id"].isna()
    ].any()  # a row with no key is not reached by a value
    unknown = rel.reached_rows(sales, customers, link, "segment", ["Unknown"])
    assert unknown.sum() == 190  # the orphans and the rows with no key
    both = rel.reached_rows(
        sales, customers, link, "segment", list(customers["segment"].unique()) + ["Unknown"]
    )
    assert both.all()  # every row is reached once every value, Unknown included, is chosen


def _upload_again(linked, name: str, table: str) -> str:
    frame = linked["frames"][table]
    got = linked["client"].post("/datasets/upload", files={"file": (name, frame.to_parquet())})
    assert got.status_code == 201, got.text
    return got.json()["dataset_id"]


def test_a_file_uploaded_twice_is_offered_once_and_never_as_a_copy_of_the_main_file(linked):
    again_products = _upload_again(linked, "products.parquet", "products")
    again_sales = _upload_again(linked, "sales.parquet", "sales")
    got = linked["client"].post(f"{URL}/suggest", json={"main_dataset_id": linked["ids"]["sales"]})
    assert got.status_code == 200, got.text
    lookups = [s["lookup"]["dataset_id"] for s in got.json()["suggestions"]]
    assert again_sales not in lookups  # a copy of the main file is not a lookup
    assert (
        again_products in lookups and linked["ids"]["products"] not in lookups
    )  # the newest copy only
