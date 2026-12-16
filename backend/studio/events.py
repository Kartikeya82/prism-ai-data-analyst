"""Server-sent events about datasets, so an open dashboard can say "A newer version exists".

The registry has no change hooks, so the stream compares what Prism holds every few seconds with
what it held before and says what changed: a new version of the data, a new name, or a deletion.
"""

import json
import time
from collections.abc import Callable, Iterator

from backend.data import registry


def snapshot() -> dict[str, tuple[str, str]]:
    """Dataset id -> (name, version) for every dataset whose file is still there."""
    return {r["id"]: (r["name"], registry.version_id(r)) for r in registry.recent(500)}


def diff(before: dict, after: dict) -> list[dict]:
    events = []
    for dataset_id, (name, version) in before.items():
        if dataset_id not in after:
            events.append({"type": "deleted", "dataset_id": dataset_id})
            continue
        new_name, new_version = after[dataset_id]
        if new_version != version:
            events.append({"type": "new_version", "dataset_id": dataset_id, "version": new_version})
        if new_name != name:
            events.append({"type": "renamed", "dataset_id": dataset_id, "name": new_name})
    return events


def stream(
    interval: float = 2.0,
    ticks: int | None = None,
    take: Callable[[], dict] = snapshot,
    pause: Callable[[float], None] = time.sleep,
) -> Iterator[str]:
    """The event stream. Each tick sends a comment line too, so that a closed page is noticed."""
    before = take()
    count = 0
    while ticks is None or count < ticks:
        pause(interval)
        count += 1
        after = take()
        for event in diff(before, after):
            yield f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
        yield ": still here\n\n"
        before = after
