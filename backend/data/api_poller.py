"""Reads a JSON address the user nominated, on a schedule, and keeps what it returns as a dataset.

The only outgoing request Prism's backend makes: GET only, to the one address the user typed in,
over https (http only to this computer), with no login, cookies or redirects, a 10 second timeout
and a 50 MB cap. What comes back is stored only in the .prism folder.

One dataset is kept per schema version: a poll that returns the same columns as the last one
replaces that dataset's file in place; a poll with different columns makes a new dataset and raises
the change as an alert (the difference from the last version).
"""

import asyncio
import json
import logging
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pandas as pd

from backend.data import registry, sources
from backend.data.ingest import ingest
from backend.data.schema import detect_schema

log = logging.getLogger("prism.poller")
TIMEOUT_SECONDS = 10.0
MAX_BYTES = 50 * 1024 * 1024
MIN_INTERVAL, MAX_INTERVAL = 10, 24 * 3600
LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}
TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests put a mock here; never set in the app
_tasks: dict[str, asyncio.Task] = {}


def check_url(url: str) -> str:
    """The address, if Prism may poll it. Raises ValueError, in words for the user."""
    parts = urlsplit(url.strip())
    local = (parts.hostname or "") in LOCAL_HOSTS
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise ValueError("Give a full address that starts with https://")
    if parts.scheme == "http" and not local:
        raise ValueError("Only https addresses, or http://localhost, can be read.")
    if parts.username or parts.password:
        raise ValueError("Prism does not send logins. Remove the user name and password.")
    return url.strip()


def check_interval(seconds: int) -> int:
    if not MIN_INTERVAL <= seconds <= MAX_INTERVAL:
        raise ValueError(f"Poll every {MIN_INTERVAL} seconds to 24 hours.")
    return seconds


async def fetch(url: str) -> object:
    """The parsed JSON at the address. Raises ValueError in words for the user."""
    try:
        async with httpx.AsyncClient(
            follow_redirects=False, timeout=TIMEOUT_SECONDS, transport=TRANSPORT
        ) as client:
            async with client.stream("GET", url, headers={"Accept": "application/json"}) as reply:
                if reply.is_redirect:
                    raise ValueError("The address redirects elsewhere. Give the final address.")
                if reply.status_code >= 400:
                    raise ValueError(f"The address answered with an error ({reply.status_code}).")
                body = bytearray()
                async for chunk in reply.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise ValueError(f"The answer is over {MAX_BYTES // 1024**2} MB.")
    except httpx.HTTPError as error:
        raise ValueError(f"Could not reach the address ({type(error).__name__}).") from error
    try:
        return json.loads(body)
    except ValueError:
        raise ValueError("The address did not return JSON.") from None


def to_table(data: object) -> pd.DataFrame:
    """A list of records, or the first list of records inside an object, as a flat table."""
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        data = lists[0] if lists else [data]
    if not isinstance(data, list) or not data or not all(isinstance(r, dict) for r in data):
        raise ValueError("The JSON is not a list of records, so it cannot be a table.")
    frame = pd.json_normalize(data)
    for name in frame.columns[frame.dtypes == object]:
        # A cell that still holds a list or an object is kept as text.
        frame[name] = frame[name].map(lambda v: json.dumps(v) if isinstance(v, (list, dict)) else v)
        if frame[name].map(type).nunique() > 1:
            frame[name] = frame[name].map(lambda v: None if v is None else str(v))
    return frame


def _store(source: dict, frame: pd.DataFrame) -> None:
    """Keep the table: in place if the columns are the last version's, else as a new dataset."""
    with tempfile.TemporaryDirectory() as folder:
        snapshot = Path(folder, "snapshot.parquet")
        try:
            frame.to_parquet(snapshot, index=False)
        except Exception as error:  # noqa: BLE001 - pyarrow raises several kinds
            raise ValueError("The JSON could not be turned into a table.") from error
        schema = detect_schema(snapshot)
        columns = {c["name"]: c["type"] for c in schema["columns"]}
        last = sources.latest(source["id"])
        if last and last["dataset_id"] and last["columns"] == columns:
            record = registry.get(last["dataset_id"])
            if record and Path(record["path"]).exists():
                shutil.copyfile(snapshot, record["path"])
                registry.update_schema(last["dataset_id"], schema)
                sources.touch(last["id"], schema["row_count"])
                return
        name = f"{urlsplit(source['target']).netloc} {pd.Timestamp.now():%d %b %H:%M}"
        dataset_id, schema = ingest(snapshot, name + ".parquet")
        sources.record_arrival(source["id"], name, dataset_id, schema)


def _fail(source: dict, message: str) -> None:
    last = sources.latest(source["id"])
    if last and last["error"] == message:
        sources.touch(last["id"])  # the same trouble again: do not fill the list
    else:
        sources.record_error(source["id"], urlsplit(source["target"]).netloc, message)


async def poll_once(source: dict) -> None:
    """One read of the address. Never raises: a problem is recorded for the panel."""
    try:
        frame = to_table(await fetch(source["target"]))
        await asyncio.to_thread(_store, source, frame)
    except ValueError as error:
        await asyncio.to_thread(_fail, source, str(error))
    except Exception:  # noqa: BLE001 - one bad poll must not stop the schedule
        log.warning("Polling %s failed", source["target"], exc_info=True)
        await asyncio.to_thread(_fail, source, "The data could not be read.")


async def _loop(source: dict) -> None:
    while True:
        await poll_once(source)
        await asyncio.sleep(source["interval"])


def start(source: dict) -> None:
    """Schedule polling. Needs a running event loop."""
    _tasks[source["id"]] = asyncio.get_running_loop().create_task(_loop(source))


def stop(source_id: str) -> None:
    if task := _tasks.pop(source_id, None):
        task.cancel()


def stop_all() -> None:
    for source_id in list(_tasks):
        stop(source_id)


def restore() -> None:
    for source in sources.listing():
        if source["kind"] == "api":
            start(source)
