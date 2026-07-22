"""Groq — Llama 3.3 70B (OpenAI-compatible)."""

from __future__ import annotations

from ..config import Settings
from ._base import LLMResult
from .openai_compat import chat

BASE_URL = "https://api.groq.com/openai/v1"


def complete(messages: list[dict], schema, s: Settings, timeout: int = 60) -> LLMResult:
    return chat(
        base_url=BASE_URL,
        api_key=s.groq_api_key,
        model=s.groq_model,
        provider="groq",
        messages=messages,
        schema=schema,
        timeout=timeout,
    )
