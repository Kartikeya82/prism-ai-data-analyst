"""The only place that talks to a model provider. Everything else calls complete()."""

import json
import logging
import os
from typing import Literal
from urllib.parse import urlsplit

import openai
from dotenv import load_dotenv
from openai import OpenAI

from orchestration.llm import custom

load_dotenv()
log = logging.getLogger("prism.llm")

# All three expose an OpenAI-compatible endpoint: (base URL, API key variable).
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    # The base URL is built from AZURE_PHI4_ENDPOINT, and the key goes in an api-key header.
    "azure": ("", "AZURE_PHI4_KEY"),
}

# "light" is Tier 2 (tool selection), "reasoning" is Tier 3 (explanation).
TIERS = {
    "light": ("LLM_TIER2", "groq", "openai/gpt-oss-120b"),
    "reasoning": ("LLM_TIER3", "groq", "openai/gpt-oss-120b"),
}


class MissingApiKey(RuntimeError):
    pass


def provider_for(tier: Literal["light", "reasoning"]) -> tuple[str, str, str]:
    """Return (model, base URL, API key variable) for a tier. An added model, picked by the user in
    the browser, comes first; its "variable" is custom:<id>, read from the private store."""
    if chosen := custom.active(tier):
        return chosen["model"], chosen["base_url"], f"custom:{chosen['id']}"
    prefix, default_provider, default_model = TIERS[tier]
    provider = os.getenv(f"{prefix}_PROVIDER", default_provider)
    model = os.getenv(f"{prefix}_MODEL", default_model)
    # OpenRouter bills for most models; this project uses only its free ones.
    if provider == "openrouter" and not model.endswith(":free"):
        raise ValueError(f"{prefix}_MODEL must be a free OpenRouter model, ending in :free")
    base_url, key_env = PROVIDERS[provider]
    if provider == "azure":
        base_url = _azure_base_url()
    return model, base_url, key_env


def _azure_base_url() -> str:
    """The resource's OpenAI-compatible route, from the endpoint given in .env (any path on it)."""
    endpoint = os.getenv("AZURE_PHI4_ENDPOINT", "").strip().strip('"')
    parts = urlsplit(endpoint)
    if parts.scheme != "https" or not parts.netloc:
        raise MissingApiKey(
            "AZURE_PHI4_ENDPOINT is not set to an https address. Add it to .env and restart the backend."
        )
    return f"https://{parts.netloc}/openai/v1/"


def _key(key_env: str) -> str:
    if key_env.startswith("custom:"):
        record = custom.get(key_env.split(":", 1)[1])
        key = record["key"] if record else ""
        # A model on this computer may need no key; the client still wants some text.
        return key or ("none" if record and record["base_url"].startswith("http://") else "")
    return os.getenv(key_env) or ""


def complete(messages: list, tools: list, tier: Literal["light", "reasoning"]) -> dict:
    """Return {"content": str | None, "tool_calls": [{"name": str, "arguments": dict}]}."""
    model, base_url, key_env = provider_for(tier)
    return _call(model, base_url, key_env, messages, tools, tier)


def _call(model: str, base_url: str, key_env: str, messages: list, tools: list, tier: str) -> dict:
    key = _key(key_env)
    if not key:
        if key_env.startswith("custom:"):
            raise MissingApiKey(f"The API key for {model} is not set. Add it in the model menu.")
        raise MissingApiKey(f"{key_env} is not set. Add it to .env and restart the backend.")
    headers = {"api-key": key} if key_env == "AZURE_PHI4_KEY" else {}
    client = OpenAI(
        base_url=base_url, api_key=key, default_headers=headers, timeout=60, max_retries=2
    )
    extra = {"tools": tools} if tools else {}
    # Only Groq's gpt-oss models are known to take this; low effort uses fewer reasoning tokens.
    if base_url == PROVIDERS["groq"][0]:
        extra["reasoning_effort"] = os.getenv("LLM_REASONING_EFFORT", "low")
    response = client.chat.completions.create(
        model=model, messages=messages, temperature=0, **extra
    )
    usage = response.usage
    if usage:  # tokens per call, so the daily limits can be watched
        cached = getattr(usage.prompt_tokens_details, "cached_tokens", 0) or 0
        log.info(
            "%s: %s prompt (%s cached) + %s completion tokens",
            tier,
            usage.prompt_tokens,
            cached,
            usage.completion_tokens,
        )
    message = response.choices[0].message
    return {
        "content": message.content,
        "tool_calls": [
            {"name": c.function.name, "arguments": json.loads(c.function.arguments)}
            for c in message.tool_calls or []
        ],
    }


PING = {
    "type": "function",
    "function": {
        "name": "ping",
        "description": "Call this tool.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}


def check(record: dict, tier: Literal["light", "reasoning"]) -> None:
    """One small call to an added model before a tier uses it. Tool selection needs a model that
    calls tools; wording a finding only needs text. Raises ValueError with a sentence to show."""
    key_env = f"custom:{record['id']}"
    try:
        if tier == "light":
            said = _call(
                record["model"],
                record["base_url"],
                key_env,
                [{"role": "user", "content": "Call the ping tool."}],
                [PING],
                tier,
            )
            if not said["tool_calls"]:
                raise ValueError(
                    "This model did not call a tool, so it cannot pick Prism's tools. Use it to word findings instead."
                )
        else:
            said = _call(
                record["model"],
                record["base_url"],
                key_env,
                [{"role": "user", "content": "Reply with the word ok."}],
                [],
                tier,
            )
            if not (said["content"] or "").strip():
                raise ValueError("This model sent back no text.")
    except MissingApiKey as error:
        raise ValueError(str(error)) from None
    except openai.APIStatusError as error:
        raise ValueError(
            f"The provider refused the request (HTTP {error.status_code}). Check the address, model id and key."
        ) from None
    except openai.OpenAIError:
        raise ValueError("Could not reach the provider. Check the address.") from None
