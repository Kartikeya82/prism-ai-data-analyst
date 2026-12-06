"""Folders and APIs that bring data in by themselves."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.data import folder_watcher, sources

router = APIRouter(prefix="/sources", tags=["sources"])


class Folder(BaseModel):
    path: str


@router.get("")
def listing() -> dict:
    return {"sources": sources.listing()}


@router.post("/folder", status_code=201)
def watch_folder(body: Folder) -> dict:
    folder = Path(body.path.strip().strip('"')).expanduser()
    if not folder.is_dir():
        raise HTTPException(422, "That is not a folder on this computer.")
    folder = folder.resolve()
    if any(s["target"] == str(folder) for s in sources.listing()):
        raise HTTPException(409, "That folder is already being watched.")
    source = sources.add("folder", str(folder))
    folder_watcher.start(source["id"], str(folder))
    return source


@router.get("/{source_id}/events")
def events(source_id: str) -> dict:
    if sources.get(source_id) is None:
        raise HTTPException(404, "There is no such source.")
    return {"events": sources.events(source_id)}


@router.delete("/{source_id}")
def stop(source_id: str) -> dict:
    if sources.get(source_id) is None:
        raise HTTPException(404, "There is no such source.")
    folder_watcher.stop(source_id)
    sources.remove(source_id)
    return {"sources": sources.listing()}
