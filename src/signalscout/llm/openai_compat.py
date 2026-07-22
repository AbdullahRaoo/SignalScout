"""Shared adapter for OpenAI-compatible chat APIs (Groq, Cerebras)."""

from __future__ import annotations

import requests

from ._base import LLMResult, ProviderError, RetryableError
from .ratelimit import parse_retry_after


def chat(
    *,
    base_url: str,
    api_key: str,
    model: str,
    provider: str,
    messages: list[dict],
    schema,
    timeout: int = 60,
) -> LLMResult:
    url = base_url.rstrip("/") + "/chat/completions"
    body: dict = {"model": model, "messages": messages}
    if schema is not None:
        # These APIs require the literal word "json" somewhere in the prompt;
        # the orchestrator guarantees that when it injects the schema instruction.
        body["response_format"] = {"type": "json_object"}

    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        r = requests.post(url, headers=headers, json=body, timeout=timeout)
    except requests.RequestException as e:
        raise RetryableError(0, f"network: {e}")

    ratelimit = {k: v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit")}
    if r.status_code == 429 or r.status_code >= 500:
        raise RetryableError(r.status_code, r.text[:300], ratelimit,
                             retry_after=parse_retry_after(dict(r.headers), r.text))
    if r.status_code >= 400:
        raise ProviderError(r.status_code, r.text[:300])

    data = r.json()
    text = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    return LLMResult(
        text=text,
        provider=provider,
        model=model,
        tokens_in=usage.get("prompt_tokens", 0),
        tokens_out=usage.get("completion_tokens", 0),
        served_local=False,
        ratelimit=ratelimit,
    )
