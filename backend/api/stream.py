"""The live stream's summary, and a snapshot of it to ask questions about."""

from fastapi import APIRouter, HTTPException
from starlette.concurrency import run_in_threadpool

from backend.data import stream

router = APIRouter(prefix="/stream", tags=["stream"])


@router.get("/summary")
def summary() -> dict:
    return stream.summary()


@router.post("/snapshot", status_code=201)
async def snapshot() -> dict:
    try:
        dataset_id, schema, name = await run_in_threadpool(stream.snapshot)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return {"dataset_id": dataset_id, "name": name, "schema": schema}
