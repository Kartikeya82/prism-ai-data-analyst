"""What is recorded about each micro-batch. Pure Python, so it is tested without Spark."""

from datetime import datetime

# The fields a healthy event carries. Anything else in a batch is schema drift.
EXPECTED = {
    "sensor": {"event_id", "sensor_id", "ts", "temperature", "humidity", "pressure"},
    "transaction": {
        "event_id",
        "account_id",
        "ts",
        "amount",
        "currency",
        "merchant_category",
        "status",
    },
}


def drift(seen: set[str], kind: str) -> list[str]:
    """The fields seen in a batch that the stream is not expected to carry, sorted."""
    return sorted(seen - EXPECTED[kind])


def summarise(
    batch_id: int,
    rows: int,
    newest_event: datetime | None,
    now: datetime,
    seen_fields: set[str],
    kind: str,
) -> dict:
    """One line for the batch log. Latency is how old the newest event was when the batch finished."""
    new_fields = drift(seen_fields, kind)
    return {
        "batch_id": batch_id,
        "at": now.isoformat(timespec="seconds"),
        "rows": rows,
        "latency_s": (
            round(max((now - newest_event).total_seconds(), 0.0), 3) if newest_event else None
        ),
        "schema_drift": bool(new_fields),
        "new_fields": new_fields,
    }
