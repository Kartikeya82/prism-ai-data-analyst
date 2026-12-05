"""A conversation about one uploaded dataset. Sessions live in memory."""

from pathlib import Path
from typing import Annotated
from uuid import uuid4

import openai
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from backend.data import registry
from orchestration import graph
from orchestration.llm.provider import MissingApiKey

router = APIRouter(prefix="/sessions")
SESSIONS: dict[str, dict] = {}
GONE = "That dataset is not here. Load the file again."


class SessionRequest(BaseModel):
    dataset_id: str


class MessageRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


@router.post("", status_code=201)
def create(request: SessionRequest):
    if registry.get(request.dataset_id) is None:
        raise HTTPException(404, GONE)
    session_id = uuid4().hex
    SESSIONS[session_id] = {"dataset_id": request.dataset_id, "history": []}
    return {"session_id": session_id}


@router.post("/{session_id}/message")
def message(session_id: str, request: MessageRequest):
    session = SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(
            404, "That conversation has ended, probably because the backend restarted. Ask again."
        )
    record = registry.get(session["dataset_id"])
    if record is None or not Path(record["path"]).exists():
        raise HTTPException(404, GONE)
    try:
        response = graph.run(
            {
                "dataset_id": record["id"],
                "dataset_schema": record["schema"],
                "question": request.message,
                "conversation_history": session["history"],
            }
        )
    except graph.NoQuery:
        raise HTTPException(
            422,
            "Prism could not turn that question into a query on this file. Try naming the columns to use.",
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
    if response["validation"] != "fail":
        session["history"].append({"question": request.message, "sql": response["code"]})
    return response
