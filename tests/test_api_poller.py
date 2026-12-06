"""Polling a JSON address the user nominated: schema versions, alerts and the limits on the request."""

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.data import api_poller, registry, sources
from backend.db import sqlite
from backend.main import app

client = TestClient(app, base_url="http://localhost")
URL = "https://example.test/api/orders"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")
    monkeypatch.setattr(api_poller, "TRANSPORT", None)
    monkeypatch.setattr(api_poller, "_tasks", {})


def serve(monkeypatch, handler):
    monkeypatch.setattr(api_poller, "TRANSPORT", httpx.MockTransport(handler))


def poll(source):
    asyncio.run(api_poller.poll_once(source))


def make_source(url=URL):
    return sources.add("api", url, 60)


ROWS = [{"id": 1, "region": "East", "total": 10.5}, {"id": 2, "region": "West", "total": 20.0}]


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.test/x",
        "http://example.test/x",
        "https://user:secret@example.test/x",
        "example.test",
        "",
    ],
)
def test_addresses_that_may_not_be_read_are_refused(url):
    with pytest.raises(ValueError):
        api_poller.check_url(url)


@pytest.mark.parametrize(
    "url", ["https://example.test/x", "http://localhost:9000/x", "http://127.0.0.1/x"]
)
def test_https_and_this_computer_are_allowed(url):
    assert api_poller.check_url(url) == url


def test_the_interval_has_limits():
    assert api_poller.check_interval(10) == 10
    for bad in (1, 9, 86401):
        with pytest.raises(ValueError):
            api_poller.check_interval(bad)


def test_a_list_or_the_first_list_in_an_object_becomes_a_table():
    assert list(api_poller.to_table(ROWS).columns) == ["id", "region", "total"]
    wrapped = api_poller.to_table({"count": 2, "results": ROWS, "meta": {"page": 1}})
    assert len(wrapped) == 2
    nested = api_poller.to_table([{"a": 1, "inner": {"b": 2}, "tags": ["x", "y"]}])
    assert set(nested.columns) == {"a", "inner.b", "tags"} and nested["tags"][0] == '["x", "y"]'
    assert len(api_poller.to_table({"a": 1, "b": [1, 2]})) == 1  # a plain object is one record
    for bad in ([], "text", [1, 2]):
        with pytest.raises(ValueError):
            api_poller.to_table(bad)


def test_the_first_poll_makes_a_dataset_and_the_same_columns_replace_it_in_place(
    store, monkeypatch
):
    rows = [ROWS]
    serve(monkeypatch, lambda request: httpx.Response(200, json=rows[0]))
    source = make_source()
    poll(source)
    (first,) = sources.events(source["id"])
    assert first["rows"] == 2 and first["diff"] is None
    rows[0] = [*ROWS, {"id": 3, "region": "East", "total": 5.0}]
    poll(source)
    (again,) = sources.events(source["id"])  # one version, one entry
    assert again["dataset_id"] == first["dataset_id"] and again["rows"] == 3
    assert registry.get(first["dataset_id"])["schema"]["row_count"] == 3


def test_new_columns_raise_an_alert_and_a_new_dataset(store, monkeypatch):
    rows = [ROWS]
    serve(monkeypatch, lambda request: httpx.Response(200, json=rows[0]))
    source = make_source()
    poll(source)
    rows[0] = [{"id": 1, "region": "East", "amount": 10.5}]
    poll(source)
    newest, oldest = sources.events(source["id"])
    assert newest["diff"]["added"] == ["amount"] and newest["diff"]["removed"] == ["total"]
    assert newest["dataset_id"] != oldest["dataset_id"]


def test_a_request_is_a_plain_get_with_no_login(store, monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=ROWS)

    serve(monkeypatch, handler)
    poll(make_source())
    (request,) = seen
    assert (
        request.method == "GET"
        and "authorization" not in request.headers
        and "cookie" not in request.headers
    )


@pytest.mark.parametrize(
    "reply, words",
    [
        (httpx.Response(302, headers={"location": "https://other.test/"}), "redirects"),
        (httpx.Response(500), "error (500)"),
        (httpx.Response(200, text="<html>no</html>"), "did not return JSON"),
        (httpx.Response(200, json=[1, 2]), "not a list of records"),
    ],
)
def test_trouble_is_shown_not_raised_and_the_same_trouble_is_not_repeated(
    store, monkeypatch, reply, words
):
    serve(monkeypatch, lambda request: reply)
    source = make_source()
    poll(source)
    poll(source)
    (event,) = sources.events(source["id"])
    assert words in event["error"] and event["dataset_id"] is None


def test_an_answer_over_the_limit_is_refused(store, monkeypatch):
    monkeypatch.setattr(api_poller, "MAX_BYTES", 100)
    serve(monkeypatch, lambda request: httpx.Response(200, content=b"[" + b"1," * 200 + b"1]"))
    source = make_source()
    poll(source)
    assert "over" in sources.events(source["id"])[0]["error"]


def test_a_timeout_or_unreachable_address_is_an_error_event(store, monkeypatch):
    def handler(request):
        raise httpx.ConnectTimeout("slow")

    serve(monkeypatch, handler)
    source = make_source()
    poll(source)
    assert "Could not reach" in sources.events(source["id"])[0]["error"]


def test_the_api_refuses_a_bad_address_and_starts_a_good_one(store, monkeypatch):
    started = []
    monkeypatch.setattr(api_poller, "start", started.append)
    assert (
        client.post(
            "/sources/api", json={"url": "http://example.test/x", "interval": 60}
        ).status_code
        == 422
    )
    assert client.post("/sources/api", json={"url": URL, "interval": 2}).status_code == 422
    made = client.post("/sources/api", json={"url": URL, "interval": 30})
    assert made.status_code == 201 and made.json()["interval"] == 30 and len(started) == 1
    assert client.post("/sources/api", json={"url": URL, "interval": 30}).status_code == 409
