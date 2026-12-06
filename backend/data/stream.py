"""The live stream: what the Spark consumer wrote (a batch log and a Delta table in .prism/stream),
summarised for the panel, logged batch by batch to MLflow, and snapshotted into a dataset."""

import asyncio
import json
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from backend.data.ingest import ingest
from backend.db import sqlite

log = logging.getLogger("prism.stream")
RECENT = 30  # batches shown in the panel
RUNNING_SECONDS = 60  # a batch newer than this means the stream is running
FOLLOW_SECONDS = 5
MAX_SNAPSHOT_ROWS = 200_000


def directory() -> Path:
    return sqlite.STORE / "stream"


def batches() -> list[dict]:
    """Every batch the consumer has logged, oldest first. A half-written last line is skipped."""
    path = directory() / "batches.jsonl"
    if not path.exists():
        return []
    found = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            found.append(json.loads(line))
        except ValueError:
            continue
    return found


def summary(now: datetime | None = None) -> dict:
    """For the panel: the recent batches, the totals, and whether batches are still arriving."""
    every = batches()
    recent = every[-RECENT:]
    now = now or datetime.now(timezone.utc)
    ago = (now - datetime.fromisoformat(every[-1]["at"])).total_seconds() if every else None
    return {
        "batches": recent,
        "total_batches": len(every),
        "total_rows": sum(b["rows"] for b in every),
        "seconds_since_last": None if ago is None else max(round(ago), 0),
        "running": ago is not None and ago < RUNNING_SECONDS,
        "schema_drift": any(b["schema_drift"] for b in recent),
        "new_fields": sorted({f for b in recent for f in b["new_fields"]}),
        "delta_ready": (directory() / "delta" / "events" / "_delta_log").is_dir(),
    }


def log_new_batches(store: Path | None = None) -> int:
    """Send each batch not yet logged to MLflow. The count already logged is kept in a file, so a
    restart does not log the same batch twice. Returns how many were logged."""
    from orchestration.tracking import mlflow_logger

    every = batches()
    marker = directory() / "logged.txt"
    done = int(marker.read_text()) if marker.exists() and marker.read_text().strip() else 0
    if done > len(every):  # the batch log was started afresh
        done = 0
    logged = 0
    for line in every[done:]:
        mlflow_logger.record_batch(line, store)
        done += 1
        logged += 1
        marker.write_text(str(done))
    return logged


async def follow() -> None:
    """Runs for as long as the backend does."""
    while True:
        try:
            await asyncio.to_thread(log_new_batches)
        except Exception:  # noqa: BLE001 - tracking must not stop the panel
            log.warning("Could not log stream batches to MLflow", exc_info=True)
        await asyncio.sleep(FOLLOW_SECONDS)


def snapshot() -> tuple[str, dict, str]:
    """The Delta table as it is now, as a dataset that can be asked about. Raises ValueError."""
    from deltalake import DeltaTable

    path = directory() / "delta" / "events"
    if not (path / "_delta_log").is_dir():
        raise ValueError("No stream data yet. Start the stream, and wait for its first batch.")
    frame = DeltaTable(str(path)).to_pyarrow_dataset().to_table().to_pandas()
    if frame.empty:
        raise ValueError("The stream has no rows yet.")
    frame = frame.sort_values("event_time").tail(MAX_SNAPSHOT_ROWS)
    name = f"Stream at {datetime.now():%H:%M:%S}.parquet"
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder, "snapshot.parquet")
        frame.to_parquet(file, index=False)
        dataset_id, schema = ingest(file, name)
    return dataset_id, schema, name
