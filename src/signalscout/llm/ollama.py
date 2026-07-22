"""Local Ollama (RTX 2060) — per-document extraction only.

Uses Ollama's `format` parameter with an explicit JSON schema for constrained
output. If Ollama isn't running, this raises RetryableError so the orchestrator
fails over to cloud extraction (the demo still runs on a machine with no GPU).
"""

from __future__ import annotations

import requests

from ..config import Settings
from ._base import LLMResult, ProviderError, RetryableError


def reachable(s: Settings, timeout: float = 1.5) -> bool:
    """Cheap liveness probe so we don't route work to an Ollama that isn't there."""
    try:
        r = requests.get(s.ollama_base_url.rstrip("/") + "/api/tags", timeout=timeout)
        return r.status_code < 400
    except requests.RequestException:
        return False


def complete(messages: list[dict], schema, s: Settings, timeout: int = 120) -> LLMResult:
    url = s.ollama_base_url.rstrip("/") + "/api/chat"
    body: dict = {
        "model": s.ollama_model,
        "messages": messages,
        "stream": False,
        "options": {"num_ctx": 8192},
    }
    if schema is not None:
        body["format"] = schema.model_json_schema()

    try:
        r = requests.post(url, json=body, timeout=timeout)
    except requests.RequestException as e:
        # Unreachable Ollama is the common case on a no-GPU box — fail over.
        raise RetryableError(0, f"ollama unreachable: {e}")

    if r.status_code >= 500:
        raise RetryableError(r.status_code, r.text[:300])
    if r.status_code >= 400:
        raise ProviderError(r.status_code, r.text[:300])

    data = r.json()
    text = data.get("message", {}).get("content", "")
    eval_dur = data.get("eval_duration", 0)  # nanoseconds
    tok_out = data.get("eval_count", 0)
    tok_s = (tok_out / (eval_dur / 1e9)) if eval_dur else None
    return LLMResult(
        text=text,
        provider="ollama",
        model=s.ollama_model,
        tokens_in=data.get("prompt_eval_count", 0),
        tokens_out=tok_out,
        served_local=True,
        local_tok_s=tok_s,
    )
