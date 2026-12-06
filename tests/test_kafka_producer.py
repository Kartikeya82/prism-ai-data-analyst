"""The simulated events: the shape is fixed, the values are reproducible, and drift adds one field."""

import random

import pytest

from streaming.kafka_producer import KINDS, make_event

SENSOR = {"event_id", "sensor_id", "ts", "temperature", "humidity", "pressure"}
TRANSACTION = {"event_id", "account_id", "ts", "amount", "currency", "merchant_category", "status"}


@pytest.mark.parametrize(
    "kind, fields, extra", [("sensor", SENSOR, "firmware"), ("transaction", TRANSACTION, "channel")]
)
def test_an_event_has_its_fields_and_drift_adds_exactly_one(kind, fields, extra):
    assert set(make_event(kind, 1, random.Random(1))) == fields
    assert set(make_event(kind, 1, random.Random(1), drift=True)) == fields | {extra}


@pytest.mark.parametrize("kind", KINDS)
def test_the_same_seed_gives_the_same_values(kind):
    def values(seed):
        rng = random.Random(seed)
        return [
            {k: v for k, v in make_event(kind, n, rng).items() if k != "ts"} for n in range(1, 20)
        ]

    assert values(7) == values(7) and values(7) != values(8)


def test_sensor_readings_stay_in_a_possible_range():
    rng = random.Random(3)
    events = [make_event("sensor", n, rng) for n in range(500)]
    assert all(0 <= e["humidity"] <= 100 for e in events)


def test_an_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        make_event("weather", 1, random.Random(1))
