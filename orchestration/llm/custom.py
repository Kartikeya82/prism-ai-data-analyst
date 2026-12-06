"""Models a user adds in the browser. They live in a private file in the git-ignored .prism folder,
next to the chats. A key is read back only by the backend, never sent to the browser, never logged.
The default is still .env; a tier uses an added model only after the user picks it."""

import json
import re
from urllib.parse import urlsplit
from uuid import uuid4

from backend.db import sqlite

TIERS = (
    "light",
    "reasoning",
)  # light picks the tool (Tier 2), reasoning words the finding (Tier 3)
LOCAL_HOSTS = ("localhost", "127.0.0.1")


def _file():
    return sqlite.STORE / "models.json"


def _load() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {
        "models": data.get("models", []),
        "active": {t: data.get("active", {}).get(t) for t in TIERS},
    }


def _save(data: dict) -> None:
    sqlite.STORE.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(data, indent=2), encoding="utf-8")


def public() -> dict:
    """What the browser may see: everything except the keys."""
    data = _load()
    return {
        "models": [
            {
                "id": m["id"],
                "name": m["name"],
                "base_url": m["base_url"],
                "model": m["model"],
                "key_hint": (
                    f"…{m['key'][-4:]}" if len(m["key"]) >= 8 else ("set" if m["key"] else "none")
                ),
            }
            for m in data["models"]
        ],
        "active": data["active"],
    }


def get(model_id: str) -> dict | None:
    return next((m for m in _load()["models"] if m["id"] == model_id), None)


def active(tier: str) -> dict | None:
    chosen = _load()["active"].get(tier)
    return get(chosen) if chosen else None


def valid_url(url: str) -> str:
    """https, or http to this computer (a model run locally needs neither a key nor the internet)."""
    parts = urlsplit(url.strip())
    local = parts.scheme == "http" and parts.hostname in LOCAL_HOSTS
    if (
        not parts.hostname
        or parts.username
        or parts.password
        or not (parts.scheme == "https" or local)
    ):
        raise ValueError(
            "The address must start with https:// (or http://localhost for a model on this computer)."
        )
    return url.strip().rstrip("/")


def add(name: str, base_url: str, model: str, key: str) -> dict:
    name, model, key = name.strip(), model.strip(), key.strip()
    if not (1 <= len(name) <= 40) or not (1 <= len(model) <= 120):
        raise ValueError("Give the model a name (up to 40 characters) and its model id.")
    if re.search(r"\s", model):
        raise ValueError("A model id has no spaces, for example openai/gpt-oss-120b.")
    url = valid_url(base_url)
    host = urlsplit(url).hostname
    if host.endswith("openrouter.ai") and not model.endswith(":free"):
        raise ValueError("Only free OpenRouter models are allowed here: their ids end in :free.")
    if not key and host not in LOCAL_HOSTS:
        raise ValueError("This provider needs an API key.")
    data = _load()
    record = {"id": uuid4().hex[:12], "name": name, "base_url": url, "model": model, "key": key}
    _save({**data, "models": [*data["models"], record]})
    return record


def remove(model_id: str) -> None:
    data = _load()
    _save(
        {
            "models": [m for m in data["models"] if m["id"] != model_id],
            "active": {
                t: (None if data["active"][t] == model_id else data["active"][t]) for t in TIERS
            },
        }
    )


def use(tier: str, model_id: str | None) -> None:
    data = _load()
    if tier not in TIERS or (model_id is not None and get(model_id) is None):
        raise ValueError("Unknown model or tier.")
    _save({**data, "active": {**data["active"], tier: model_id}})
