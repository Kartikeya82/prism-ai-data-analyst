"""Chats, kept in Prism's own folder (.prism/prism.db) so that they outlast the browser.

A chat is stored whole, as the browser sends it: its data source, and each question with its
answer. Nothing leaves this computer. The functions are the only place that knows it is SQLite.
"""

import json

from backend.db.sqlite import connect

SCHEMA = """CREATE TABLE IF NOT EXISTS chats (
    id TEXT PRIMARY KEY, updated REAL NOT NULL, title TEXT NOT NULL, source TEXT NOT NULL,
    questions INTEGER NOT NULL, search TEXT NOT NULL, body TEXT NOT NULL)"""


def _connection():
    connection = connect()
    connection.execute(SCHEMA)
    return connection


def save(chat: dict) -> None:
    turns = chat["turns"]
    dataset = chat["dataset"]
    source = dataset.get("database", {}).get("table") or dataset.get("name", "")
    title = (turns[0]["question"] if turns else dataset.get("name", "Chat"))[:200]
    search = " ".join(f"{t.get('question', '')} {t.get('finding', '')}" for t in turns)
    with _connection() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO chats VALUES (?, ?, ?, ?, ?, ?, ?)",
            (chat["id"], chat["updated"], title, source, len(turns), search, json.dumps(chat)),
        )


def get(chat_id: str) -> dict | None:
    with _connection() as connection:
        row = connection.execute("SELECT body FROM chats WHERE id = ?", (chat_id,)).fetchone()
    return json.loads(row["body"]) if row else None


def find_answer(answer_id: str) -> tuple[dict, int] | None:
    """The saved chat that holds this answer, and the turn it is."""
    with _connection() as connection:
        rows = connection.execute(
            "SELECT body FROM chats WHERE instr(body, ?) > 0", (answer_id,)
        ).fetchall()
    for row in rows:
        chat = json.loads(row["body"])
        for number, turn in enumerate(chat["turns"]):
            if (turn.get("answer") or {}).get("answer_id") == answer_id:
                return chat, number
    return None


def delete(chat_id: str) -> None:
    with _connection() as connection:
        connection.execute("DELETE FROM chats WHERE id = ?", (chat_id,))


def summaries(query: str = "") -> list[dict]:
    """Newest first. A query matches the questions and findings, ignoring capitals."""
    words = [w for w in query.lower().split() if w]
    where = " AND ".join(
        "lower(search || ' ' || title || ' ' || source) LIKE ? ESCAPE '\\'" for _ in words
    )
    patterns = [
        "%" + w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for w in words
    ]
    sql = "SELECT id, updated, title, source, questions FROM chats"
    sql += f" WHERE {where}" if words else ""
    with _connection() as connection:
        rows = connection.execute(sql + " ORDER BY updated DESC", patterns).fetchall()
    return [dict(row) for row in rows]
