"""Studio Week 4, part two: history and undo, the edit lock, migrations, dataset events and the
field remapping offered when the data changes."""

import copy
import json

from backend.data import registry
from backend.studio import events, migrations, store
from backend.studio.spec import SPEC_VERSION, parse
from tests.studio.helpers import BASE, run


def normal(spec: dict) -> dict:
    """A spec as it is stored: every default filled in."""
    return parse(spec).model_dump(mode="json")


def numbers(result: dict) -> dict:
    return {k: (t.get("value"), t.get("rows")) for k, t in result["tiles"].items()}


def edited(spec: dict, title: str) -> dict:
    changed = copy.deepcopy(spec)
    changed["tiles"][0]["title"] = title
    return changed


# --- history, undo and redo ----------------------------------------------------------------------


def test_undo_returns_to_an_identical_spec_and_identical_numbers(dashboard):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"
    before = run(dashboard)
    smaller = copy.deepcopy(dashboard["spec"])
    smaller["tiles"] = [t for t in smaller["tiles"] if t["id"] != "count"]
    smaller["layout"] = [p for p in smaller["layout"] if p["tile"] != "count"]
    changed = client.post(f"{base}/patch", json={"spec": smaller, "summary": "Removes 1 tile"})
    assert changed.status_code == 200 and changed.json()["can_undo"]
    assert "count" not in run(dashboard)["tiles"]
    undone = client.post(f"{base}/undo")
    assert undone.status_code == 200 and undone.json()["spec"] == normal(dashboard["spec"])
    assert numbers(run(dashboard)) == numbers(before)
    redone = client.post(f"{base}/redo")
    assert redone.json()["spec"] == normal(smaller) and not redone.json()["can_redo"]


def test_a_new_change_after_undo_drops_what_could_have_been_redone(dashboard):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"
    client.put(base, json=edited(dashboard["spec"], "One"))
    client.post(f"{base}/undo")
    assert client.get(base).json()["can_redo"]
    client.put(base, json=edited(dashboard["spec"], "Two"))
    assert not client.get(base).json()["can_redo"]
    assert client.post(f"{base}/redo").status_code == 409


def test_nothing_to_undo_is_said_plainly(dashboard):
    base = f"{BASE}/dashboards/{dashboard['id']}"
    for _ in range(5):
        dashboard["client"].post(f"{base}/undo")
    refused = dashboard["client"].post(f"{base}/undo")
    assert refused.status_code == 409 and "nothing to undo" in refused.json()["detail"]


def test_the_history_keeps_fifty_entries(dashboard):
    for n in range(60):
        store.save(dashboard["id"], edited(dashboard["spec"], f"Version {n}"))
    steps = 0
    while store.step(dashboard["id"], -1):
        steps += 1
    assert steps == store.HISTORY_KEPT - 1
    assert store.load(dashboard["id"])["spec"]["tiles"][0]["title"] == "Version 10"


def test_saving_the_same_spec_adds_no_history(dashboard):
    base = f"{BASE}/dashboards/{dashboard['id']}"
    for _ in range(3):  # the fixture saved this spec once already
        dashboard["client"].put(base, json=dashboard["spec"])
    assert store.step(dashboard["id"], -1)  # back to the starter dashboard it was created as
    assert not store.step(dashboard["id"], -1)


# --- two windows ---------------------------------------------------------------------------------


def test_the_second_window_cannot_overwrite_the_first(dashboard):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"
    one, two = {"X-Studio-Window": "one"}, {"X-Studio-Window": "two"}
    assert client.post(f"{base}/lock", json={"window": "one"}).json() == {"held": True}
    assert client.post(f"{base}/lock", json={"window": "two"}).json() == {"held": False}
    assert client.get(base, headers=two).json()["lock"]["held_by_another_window"]
    assert not client.get(base, headers=one).json()["lock"]["held_by_another_window"]
    mine = edited(dashboard["spec"], "From one")
    assert client.put(base, json=mine, headers=one).status_code == 200
    refused = client.put(base, json=edited(dashboard["spec"], "From two"), headers=two)
    assert refused.status_code == 409 and "Another window" in refused.json()["detail"]
    assert client.post(f"{base}/undo", headers=two).status_code == 409
    assert client.get(base).json()["spec"] == normal(mine)  # the first window's work is intact


def test_taking_over_moves_the_lock(dashboard):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"
    client.post(f"{base}/lock", json={"window": "one"})
    assert client.post(f"{base}/lock", json={"window": "two", "take_over": True}).json()["held"]
    assert (
        client.put(base, json=dashboard["spec"], headers={"X-Studio-Window": "one"}).status_code
        == 409
    )
    assert (
        client.put(base, json=dashboard["spec"], headers={"X-Studio-Window": "two"}).status_code
        == 200
    )


def test_a_window_that_went_quiet_loses_the_lock(dashboard, monkeypatch):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"
    client.post(f"{base}/lock", json={"window": "one"})
    monkeypatch.setattr(store, "LOCK_SECONDS", -1)
    assert client.post(f"{base}/lock", json={"window": "two"}).json() == {"held": True}


# --- migrations ----------------------------------------------------------------------------------


def test_migration_framework_brings_a_fake_version_zero_up_to_date():
    def from_zero(spec: dict) -> dict:
        out = dict(spec)
        out["measures"] = out.pop("totals")
        return out

    old = {"spec_version": 0, "totals": [{"id": "m", "op": "count"}]}
    new = migrations.migrate(old, {**migrations.MIGRATIONS, 0: from_zero})
    assert new["spec_version"] == SPEC_VERSION and new["measures"] == [{"id": "m", "op": "count"}]
    assert "totals" not in new


def test_a_missing_or_future_step_is_refused_with_a_reason():
    import pytest

    with pytest.raises(migrations.MigrationError, match="no way"):
        migrations.migrate({"spec_version": 0}, {})
    with pytest.raises(migrations.MigrationError, match="this Studio reads"):
        migrations.migrate({"spec_version": 99}, {})


def test_an_old_saved_dashboard_is_migrated_when_it_is_opened(dashboard, monkeypatch):
    old = copy.deepcopy(dashboard["spec"])
    old["totals"] = old.pop("measures")
    old["spec_version"] = 0
    store.save(dashboard["id"], old)

    def from_zero(spec: dict) -> dict:
        out = dict(spec)
        out["measures"] = out.pop("totals")
        return out

    monkeypatch.setitem(migrations.MIGRATIONS, 0, from_zero)
    opened = dashboard["client"].get(f"{BASE}/dashboards/{dashboard['id']}")
    assert opened.status_code == 200 and normal(opened.json()["spec"]) == normal(dashboard["spec"])


# --- dataset events ------------------------------------------------------------------------------


def test_diff_names_new_versions_renames_and_deletions():
    before = {"a": ("sales", "v1"), "b": ("costs", "v1"), "c": ("old", "v1")}
    after = {"a": ("sales", "v2"), "b": ("expenses", "v1"), "d": ("fresh", "v1")}
    got = events.diff(before, after)
    assert {"type": "new_version", "dataset_id": "a", "version": "v2"} in got
    assert {"type": "renamed", "dataset_id": "b", "name": "expenses"} in got
    assert {"type": "deleted", "dataset_id": "c"} in got
    assert len(got) == 3  # a dataset that is only new is not an event


def test_the_stream_sends_each_change_as_an_event():
    states = iter([{"a": ("x", "1")}, {"a": ("x", "2")}, {"a": ("x", "2")}])
    sent = list(events.stream(0, ticks=2, take=lambda: next(states), pause=lambda _: None))
    assert sent[0].startswith("event: new_version\n") and '"version": "2"' in sent[0]
    assert sent[1] == ": still here\n\n" and sent[2] == ": still here\n\n"


def test_the_events_endpoint_is_an_event_stream(dashboard, monkeypatch):
    monkeypatch.setattr(events, "stream", lambda: iter(["event: deleted\ndata: {}\n\n"]))
    got = dashboard["client"].get(f"{BASE}/datasets/events")
    assert got.headers["content-type"].startswith("text/event-stream")
    assert got.text == "event: deleted\ndata: {}\n\n"


# --- a newer version, and field remapping --------------------------------------------------------


def _schema_with(dataset_id: str, change) -> None:
    record = registry.get(dataset_id)
    schema = json.loads(json.dumps(record["schema"]))
    change(schema["columns"])
    registry.update_schema(dataset_id, schema)


def test_a_new_column_marks_the_dashboard_changed_and_accepting_it_clears_that(dashboard):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"
    _schema_with(dashboard["dataset_id"], lambda cols: cols.append({**cols[0], "name": "extra"}))
    assert client.get(base).json()["compatibility"]["state"] == "Changed"
    accepted = client.post(f"{base}/remap", json={"mapping": {}})
    assert accepted.status_code == 200 and accepted.json()["compatibility"]["state"] == "Compatible"


def test_a_renamed_column_breaks_the_dashboard_and_remapping_repairs_it(dashboard):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"

    def rename(cols):
        next(c for c in cols if c["name"] == "amount")["name"] = "total_amount"

    _schema_with(dashboard["dataset_id"], rename)
    assert client.get(base).json()["compatibility"]["state"] == "Broken"
    fixed = client.post(f"{base}/remap", json={"mapping": {"amount": "total_amount"}})
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["compatibility"]["state"] == "Compatible"
    assert all(m.get("field") != "amount" for m in fixed.json()["spec"]["measures"])
    assert client.post(f"{base}/undo").json()["compatibility"]["state"] == "Broken"


def test_a_remap_that_would_not_work_is_refused(dashboard):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"
    missing = client.post(f"{base}/remap", json={"mapping": {"amount": "nope"}})
    assert missing.status_code == 422 and "no column 'nope'" in missing.json()["detail"]
    wrong_type = client.post(f"{base}/remap", json={"mapping": {"amount": "region"}})
    assert wrong_type.status_code == 422
