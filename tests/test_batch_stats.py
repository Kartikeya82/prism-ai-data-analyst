"""The line recorded for each micro-batch, without Spark."""

from datetime import datetime, timedelta, timezone

from streaming.batch_stats import drift, summarise

NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)
SENSOR = {"event_id", "sensor_id", "ts", "temperature", "humidity", "pressure"}


def test_a_healthy_batch_has_no_drift():
    line = summarise(3, 40, NOW - timedelta(seconds=2.5), NOW, SENSOR, "sensor")
    assert line == {
        "batch_id": 3,
        "at": "2026-12-06T12:00:00+00:00",
        "rows": 40,
        "latency_s": 2.5,
        "schema_drift": False,
        "new_fields": [],
    }


def test_an_unexpected_field_is_drift_and_is_named():
    assert drift(SENSOR | {"firmware"}, "sensor") == ["firmware"]
    line = summarise(4, 10, NOW, NOW, SENSOR | {"firmware"}, "sensor")
    assert line["schema_drift"] and line["new_fields"] == ["firmware"]


def test_a_missing_field_is_not_drift_and_a_clock_ahead_is_not_negative():
    assert drift({"event_id"}, "sensor") == []
    assert summarise(1, 1, NOW + timedelta(seconds=5), NOW, SENSOR, "sensor")["latency_s"] == 0.0


def test_latency_is_unknown_without_an_event_time():
    assert summarise(1, 1, None, NOW, SENSOR, "sensor")["latency_s"] is None


def test_the_transaction_stream_has_its_own_expected_fields():
    assert drift({"event_id", "amount", "channel"}, "transaction") == ["channel"]
