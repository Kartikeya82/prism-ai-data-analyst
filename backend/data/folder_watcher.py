"""Watches a folder the user names. A CSV, Parquet or JSON file that appears in it is loaded as a
dataset, and what changed in its columns since the last file is recorded."""

import logging
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from backend.data import sources
from backend.data.ingest import ingest

log = logging.getLogger("prism.watcher")
SUFFIXES = {".csv", ".parquet", ".json"}
SETTLE_SECONDS = 1.0  # a file is read only once its size has stopped changing for this long
GIVE_UP_SECONDS = 60.0
_observers: dict[str, "Observer"] = {}


def _settled(path: Path, settle: float, give_up: float) -> bool:
    """True once the file stops growing; False if it vanishes or never stops."""
    deadline, last = time.monotonic() + give_up, -1
    while time.monotonic() < deadline:
        try:
            size = path.stat().st_size
        except OSError:
            return False
        if size == last and size > 0:
            return True
        last = size
        time.sleep(settle)
    return False


def take_in(source_id: str, path: Path, settle: float = SETTLE_SECONDS) -> None:
    """Load one arrived file. Never raises: a problem is recorded as an event for the panel."""
    try:
        if not _settled(path, settle, GIVE_UP_SECONDS):
            sources.record_error(source_id, path.name, "The file was removed or kept changing.")
            return
        dataset_id, schema = ingest(path, path.name)
        sources.record_arrival(source_id, path.name, dataset_id, schema)
    except Exception as error:  # noqa: BLE001 - shown to the user in the arrivals list
        message = str(error) if isinstance(error, ValueError) else "The file could not be read."
        log.warning("Could not take in %s", path, exc_info=True)
        sources.record_error(source_id, path.name, f"Could not read {path.name}: {message}")


class _Handler(FileSystemEventHandler):
    def __init__(self, source_id: str):
        self.source_id = source_id
        self._seen: set[str] = set()
        self._lock = threading.Lock()

    def _arrived(self, raw: str | bytes) -> None:
        path = Path(raw if isinstance(raw, str) else raw.decode())
        if path.suffix.lower() not in SUFFIXES or path.name.startswith((".", "~")):
            return
        with self._lock:
            if str(path) in self._seen:
                return
            self._seen.add(str(path))
        threading.Thread(target=self._run, args=(path,), daemon=True).start()

    def _run(self, path: Path) -> None:
        take_in(self.source_id, path)
        with self._lock:
            self._seen.discard(str(path))  # the same name may arrive again later

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._arrived(event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._arrived(event.dest_path)


def start(source_id: str, folder: str) -> None:
    observer = Observer()
    observer.schedule(_Handler(source_id), folder, recursive=False)
    observer.daemon = True
    observer.start()
    _observers[source_id] = observer


def stop(source_id: str) -> None:
    if observer := _observers.pop(source_id, None):
        observer.stop()


def stop_all() -> None:
    for source_id in list(_observers):
        stop(source_id)


def restore() -> None:
    """After a restart, watch again every folder that was being watched."""
    for source in sources.listing():
        if source["kind"] == "folder":
            if Path(source["target"]).is_dir():
                start(source["id"], source["target"])
            else:
                log.warning("The watched folder %s no longer exists", source["target"])
