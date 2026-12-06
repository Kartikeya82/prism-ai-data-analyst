"""Which model answers, and the models a user adds. Keys never leave the backend."""

import os
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from orchestration.llm import custom, provider

router = APIRouter(prefix="/models", tags=["models"])
LABELS = {
    "light": "Picks the analysis tool",
    "reasoning": "Words the finding",
}


class NewModel(BaseModel):
    name: str
    base_url: str
    model: str
    api_key: str = ""


class Choice(BaseModel):
    tier: str
    id: str | None = None


def _describe(tier: str) -> dict:
    model, base_url, key_env = provider.provider_for(tier)
    added = key_env.startswith("custom:")
    prefix, default_provider, _ = provider.TIERS[tier]
    return {
        "tier": tier,
        "label": LABELS[tier],
        "model": model,
        "provider": (
            custom.get(key_env.split(":", 1)[1])["name"]
            if added
            else os.getenv(f"{prefix}_PROVIDER", default_provider)
        ),
        "host": urlsplit(base_url).hostname or "",
        "source": "added" if added else ".env",
        "key_set": bool(provider._key(key_env)),
        "id": key_env.split(":", 1)[1] if added else None,
    }


def _state() -> dict:
    return {"tiers": [_describe(t) for t in custom.TIERS], **custom.public()}


@router.get("")
def list_models() -> dict:
    return _state()


@router.post("")
def add_model(request: NewModel) -> dict:
    try:
        custom.add(request.name, request.base_url, request.model, request.api_key)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return _state()


@router.post("/use")
def use_model(request: Choice) -> dict:
    """Makes a tier use an added model (after one small test call), or .env again if `id` is null."""
    try:
        if request.id is not None:
            record = custom.get(request.id)
            if record is None or request.tier not in custom.TIERS:
                raise ValueError("Unknown model or tier.")
            provider.check(record, request.tier)
        custom.use(request.tier, request.id)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return _state()


@router.delete("/{model_id}")
def delete_model(model_id: str) -> dict:
    custom.remove(model_id)
    return _state()
