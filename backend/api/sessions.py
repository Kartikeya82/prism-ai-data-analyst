"""A conversation about one uploaded dataset or SQLite table. Sessions live in memory."""

from pathlib import Path
from typing import Annotated
from uuid import uuid4

import openai
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from backend.api.connections import describe_table
from backend.data import registry
from orchestration import graph
from orchestration.llm.provider import MissingApiKey
from orchestration.response import why

router = APIRouter(prefix="/sessions")
SESSIONS: dict[str, dict] = {}
GONE = "That dataset is not here. Load the file again."
DATABASE_GONE = "That database is not there any more. Connect to it again."


class SessionRequest(BaseModel):
    dataset_id: str | None = None
    database: str | None = None  # the path of a SQLite file
    table: str | None = None


class MessageRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


@router.post("", status_code=201)
def create(request: SessionRequest):
    given = request.model_dump(exclude_none=True)
    if given.keys() == {"dataset_id"}:
        if registry.get(request.dataset_id) is None:
            raise HTTPException(404, GONE)
        session = {"source": given}
    elif given.keys() == {"database", "table"}:
        # Described here rather than taken from the browser.
        found = describe_table(request.database, request.table)
        source = {"database": found["database"]["path"], "table": request.table}
        session = {"source": source, "schema": found["schema"]}
    else:
        raise HTTPException(422, "Give a dataset_id, or a database and a table.")
    session_id = uuid4().hex
    SESSIONS[session_id] = {**session, "history": []}
    return {"session_id": session_id}


@router.post("/{session_id}/message")
def message(session_id: str, request: MessageRequest):
    session = SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(
            404, "That conversation has ended, probably because the backend restarted. Ask again."
        )
    source = session["source"]
    if "dataset_id" in source:
        record = registry.get(source["dataset_id"])
        if record is None or not Path(record["path"]).exists():
            raise HTTPException(404, GONE)
        schema = record["schema"]
    else:
        if not Path(source["database"]).is_file():
            raise HTTPException(404, DATABASE_GONE)
        schema = session["schema"]
    last = session.get("last")
    if last and why.asks_why(request.message, [c["name"] for c in schema["columns"]]):
        return why.explain(last)
    try:
        response = graph.run(
            {
                "source": source,
                "dataset_schema": schema,
                "question": request.message,
                "conversation_history": session["history"],
            }
        )
    except graph.NoQuery:
        raise HTTPException(
            422,
            "Prism could not turn that question into a query or analysis of this data. Try naming the columns to use.",
        ) from None
    except MissingApiKey as error:
        raise HTTPException(503, str(error)) from None
    # Provider messages are not passed on: some repeat part of the key.
    except openai.RateLimitError:
        raise HTTPException(
            429, "The model provider's rate limit was reached. Wait a minute and ask again."
        ) from None
    except openai.APIStatusError as error:
        raise HTTPException(
            502, f"The model provider refused the request (HTTP {error.status_code})."
        ) from None
    except openai.APIError:
        raise HTTPException(502, "Could not reach the model provider.") from None
    if response.get("sections"):
        label = (
            f"the table {source['table']} in {Path(source['database']).name}"
            if "table" in source
            else (record["name"] if "dataset_id" in source else "")
        )
        session["report"] = {"subtitle": label, "sections": response["sections"]}
        response["report_url"] = f"/sessions/{session_id}/report"
    if response["result"] is not None:
        turn = {key: response[key] for key in ("tool", "arguments")}
        session["history"].append({"question": request.message, **turn})
        session["last"] = {**response, "question": request.message}
    return response
