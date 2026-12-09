"""Uploading datasets and previewing them. Nothing here leaves the machine."""

from pathlib import Path, PurePath
from typing import BinaryIO
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from backend.data import origins, registry
from backend.data.register import parquet_schema, s3_schema
from backend.data.schema import (
    SUFFIXES,
    detect_schema,
    preview_rows,
    read_sheets,
    read_table,
    sheet_count,
    typed,
)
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


def _store(source: BinaryIO, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    with target.open("wb") as out:
        while chunk := source.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                raise _too_large()
            out.write(chunk)


def _workbook(path: Path, name: str) -> dict:
    """Each sheet of a workbook saved and registered as a dataset of its own."""
    tables, skipped = read_sheets(path)
    if not tables:
        reasons = " ".join(f"{s['sheet']}: {s['reason']}" for s in skipped)
        raise ValueError(f"No sheet holds a table. {reasons}")
    saved = []
    try:
        for sheet, frame in tables.items():
            dataset_id = uuid4().hex
            target = path.with_name(f"{dataset_id}.parquet")
            saved.append((dataset_id, sheet, target))
            typed(frame).to_parquet(target, index=False)
        sheets = []
        for dataset_id, sheet, target in saved:
            schema = detect_schema(target)
            label = f"{PurePath(name).stem} - {sheet}"
            registry.add(dataset_id, label, target, schema)
            origins.add(dataset_id, "sheet", {"workbook": name, "sheet": sheet})
            sheets.append({"dataset_id": dataset_id, "name": label, "schema": schema})
    except BaseException:
        for _, _, target in saved:
            target.unlink(missing_ok=True)
        raise
    path.unlink()  # the sheets are what Prism reads from now on
    return {"workbook": name, "sheets": sheets, "skipped": skipped}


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
            await run_in_threadpool(_store, file.file, target)
            if suffix == ".xlsx" and await run_in_threadpool(sheet_count, target) > 1:
                return await run_in_threadpool(_workbook, target, name)
            schema = await run_in_threadpool(detect_schema, target)
            registry.add(dataset_id, name, target, schema)
        except ValueError as error:
            target.unlink(missing_ok=True)
            raise HTTPException(422, f"Could not read {name}: {error}") from error
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    return {"dataset_id": dataset_id, "name": name, "schema": schema}


class RegisterRequest(BaseModel):
    path: str


@router.post("/register", status_code=201)
def register(request: RegisterRequest):
    """A Parquet file too large to upload, used where it is (nothing is copied or loaded)."""
    dataset_id = uuid4().hex
    if request.path.startswith(("s3://", "s3a://")):
        # An object in the S3 store: a small pointer file stands for it, so the dataset is listed like any other.
        try:
            schema = s3_schema(request.path)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        path = sqlite.STORE / "uploads" / f"{dataset_id}.s3"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(request.path.replace("s3a://", "s3://"), encoding="utf-8")
        name = request.path.rsplit("/", 1)[-1]
    else:
        path = Path(request.path)
        try:
            schema = parquet_schema(path)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        name = path.name
    registry.add(dataset_id, name, path, schema)
    return {"dataset_id": dataset_id, "name": name, "schema": schema}


@router.get("")
def recent():
    return {
        "datasets": [
            {"dataset_id": r["id"], "name": r["name"], "schema": r["schema"]}
            for r in registry.recent()
        ]
    }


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
