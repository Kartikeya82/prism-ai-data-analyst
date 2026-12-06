"""Uploading datasets and previewing them. Nothing here leaves the machine."""

from pathlib import Path, PurePath
from typing import BinaryIO
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from backend.data import registry
from backend.data.schema import SUFFIXES, DatasetSchema, detect_schema, preview_rows, read_table
from backend.db import sqlite

MAX_UPLOAD_BYTES = 200 * 1024 * 1024
FRAMING_BYTES = 1024 * 1024  # room for the multipart envelope around the file
PREVIEW_ROWS = 100

router = APIRouter(prefix="/datasets")


def _too_large() -> HTTPException:
    return HTTPException(413, f"The file is over the {MAX_UPLOAD_BYTES // 1024**2} MB limit.")


def _display_name(filename: str) -> str:
    name = PurePath(filename.replace("\\", "/")).name
    return "".join(c for c in name if c.isprintable())[:255]


def _store(source: BinaryIO, target: Path) -> DatasetSchema:
    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    with target.open("wb") as out:
        while chunk := source.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                raise _too_large()
            out.write(chunk)
    return detect_schema(target)


@router.post("/upload", status_code=201)
async def upload(request: Request):
    # Checked before the body is read, so an oversized upload is never spooled to disk.
    length = request.headers.get("content-length")
    if length is None:
        raise HTTPException(411, "The upload did not state its size.")
    if int(length) > MAX_UPLOAD_BYTES + FRAMING_BYTES:
        raise _too_large()

    async with request.form(max_files=1, max_fields=1) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile) or not file.filename:
            raise HTTPException(400, "Choose a file to upload.")
        name = _display_name(file.filename)
        suffix = Path(name).suffix.lower()
        if suffix not in SUFFIXES:
            raise HTTPException(415, "Prism reads CSV, Excel (.xlsx), Parquet and JSON files.")

        # The stored name is ours; the uploaded name is only ever displayed.
        dataset_id = uuid4().hex
        target = sqlite.STORE / "uploads" / f"{dataset_id}{suffix}"
        try:
            schema = await run_in_threadpool(_store, file.file, target)
            registry.add(dataset_id, name, target, schema)
        except ValueError as error:
            target.unlink(missing_ok=True)
            raise HTTPException(422, f"Could not read {name}: {error}") from error
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    return {"dataset_id": dataset_id, "name": name, "schema": schema}


@router.get("/{dataset_id}")
def one(dataset_id: str):
    record = registry.get(dataset_id)
    if record is None:
        raise HTTPException(404, "That dataset is not here. Load the file again.")
    return {"dataset_id": record["id"], "name": record["name"], "schema": record["schema"]}


@router.get("/{dataset_id}/preview")
def preview(dataset_id: str):
    record = registry.get(dataset_id)
    if record is None or not Path(record["path"]).exists():
        raise HTTPException(404, "That dataset is not here. Load the file again.")
    try:
        frame = read_table(Path(record["path"]), nrows=PREVIEW_ROWS)
    except ValueError as error:
        raise HTTPException(422, f"Could not read {record['name']}: {error}") from error
    return preview_rows(frame)
