"""The only place that talks to a model provider. Everything else calls complete()."""

import json
import os
from typing import Literal

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# All three expose an OpenAI-compatible endpoint: (base URL, API key variable).
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
}

# "light" is Tier 2 (tool selection), "reasoning" is Tier 3 (explanation).
TIERS = {
    "light": ("LLM_TIER2", "groq", "openai/gpt-oss-120b"),
    "reasoning": ("LLM_TIER3", "groq", "openai/gpt-oss-120b"),
}


class MissingApiKey(RuntimeError):
    pass


def provider_for(tier: Literal["light", "reasoning"]) -> tuple[str, str, str]:
    """Return (model, base URL, API key variable) for a tier."""
    prefix, default_provider, default_model = TIERS[tier]
    provider = os.getenv(f"{prefix}_PROVIDER", default_provider)
    model = os.getenv(f"{prefix}_MODEL", default_model)
    # OpenRouter bills for most models; this project uses only its free ones.
    if provider == "openrouter" and not model.endswith(":free"):
        raise ValueError(f"{prefix}_MODEL must be a free OpenRouter model, ending in :free")
    return (model, *PROVIDERS[provider])


def complete(messages: list, tools: list, tier: Literal["light", "reasoning"]) -> dict:
    """Return {"content": str | None, "tool_calls": [{"name": str, "arguments": dict}]}."""
    model, base_url, key_env = provider_for(tier)
    key = os.getenv(key_env)
    if not key:
        raise MissingApiKey(f"{key_env} is not set. Add it to .env and restart the backend.")
    client = OpenAI(base_url=base_url, api_key=key, timeout=60, max_retries=2)
    extra = {"tools": tools} if tools else {}
    response = client.chat.completions.create(
        model=model, messages=messages, temperature=0, **extra
    )
    message = response.choices[0].message
    return {
        "content": message.content,
        "tool_calls": [
            {"name": c.function.name, "arguments": json.loads(c.function.arguments)}
            for c in message.tool_calls or []
        ],
    }
