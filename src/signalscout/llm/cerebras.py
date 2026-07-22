"""Cerebras — optional 3rd failover (OpenAI-compatible)."""

from __future__ import annotations

from ..config import Settings
from ._base import LLMResult
from .openai_compat import chat

BASE_URL = "https://api.cerebras.ai/v1"


def complete(messages: list[dict], schema, s: Settings, timeout: int = 60) -> LLMResult:
    return chat(
        base_url=BASE_URL,
        api_key=s.cerebras_api_key,
        model=s.cerebras_model,
        provider="cerebras",
        messages=messages,
        schema=schema,
        timeout=timeout,
    )
