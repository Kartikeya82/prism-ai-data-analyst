"""Takes a file that arrived by itself (a watched folder, a polled API) into the dataset registry,
the same way an upload does: a copy in .prism/uploads, a schema found by rules, a registry entry."""

import shutil
from pathlib import Path
from uuid import uuid4

from backend.data import registry
from backend.data.schema import DatasetSchema, detect_schema
from backend.db import sqlite

MAX_BYTES = 200 * 1024 * 1024  # the same limit as an upload


def ingest(source: Path, name: str) -> tuple[str, DatasetSchema]:
    """Copy the file in and register it. Raises ValueError, in words for the user, if it is too big
    or cannot be read; nothing is left behind then."""
    if source.stat().st_size > MAX_BYTES:
        raise ValueError(f"The file is over the {MAX_BYTES // 1024**2} MB limit.")
    dataset_id = uuid4().hex
    target = sqlite.STORE / "uploads" / f"{dataset_id}{source.suffix.lower()}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    try:
        schema = detect_schema(target)
        registry.add(dataset_id, name, target, schema)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return dataset_id, schema
