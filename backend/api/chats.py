import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from backend.db import chats
from backend.reporting.html_report import render_answer

router = APIRouter(prefix="/chats")
ID = re.compile(r"[A-Za-z0-9-]{8,64}")


class Chat(BaseModel):
    id: str
    dataset: dict
    turns: list[dict] = Field(min_length=1)
    updated: float


def _valid(chat_id: str) -> str:
    if not ID.fullmatch(chat_id):
        raise HTTPException(422, "That is not a chat id.")
    return chat_id


@router.get("")
def list_chats(q: str = ""):
    return {"chats": chats.summaries(q[:200])}


def _answer(answer_id: str) -> tuple[dict, int]:
    found = chats.find_answer(_valid(answer_id))
    if found is None:
        raise HTTPException(404, "The chat with that answer is not saved any more.")
    return found


@router.get("/answer/{answer_id}")
def where_is(answer_id: str):
    chat, turn = _answer(answer_id)
    return {"chat_id": chat["id"], "turn": turn}


@router.get("/report/{answer_id}")
def report(answer_id: str):
    chat, turn = _answer(answer_id)
    dataset = chat["dataset"]
    source = dataset.get("database", {}).get("table") or dataset.get("name", "")
    # A fixed file name: nothing from the data reaches a header.
    return HTMLResponse(
        render_answer(source, chat["turns"][turn]["answer"]),
        headers={"Content-Disposition": 'attachment; filename="prism-report.html"'},
    )


@router.get("/{chat_id}")
def get_chat(chat_id: str):
    chat = chats.get(_valid(chat_id))
    if chat is None:
        raise HTTPException(404, "That chat is not saved.")
    return chat


@router.put("/{chat_id}")
def save_chat(chat_id: str, chat: Chat):
    if chat.id != _valid(chat_id):
        raise HTTPException(422, "The chat id does not match.")
    chats.save(chat.model_dump())
    return {"saved": True}


@router.delete("/{chat_id}")
def delete_chat(chat_id: str):
    chats.delete(_valid(chat_id))
    return {"deleted": True}
