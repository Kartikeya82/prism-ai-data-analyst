"""Prism's own storage: the .prism folder at the repository root, ignored by git."""

import sqlite3
from pathlib import Path

STORE = Path(__file__).resolve().parents[2] / ".prism"


def connect() -> sqlite3.Connection:
    STORE.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(STORE / "prism.db")
    connection.row_factory = sqlite3.Row
    return connection
