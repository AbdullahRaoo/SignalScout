"""Google AI Studio — Gemini (REST, keyless SDK by design).

We call the REST endpoint directly so failover and rate-limit handling are fully
under our control rather than hidden inside an SDK.
"""

from __future__ import annotations

import json

import requests

from ..config import Settings
from ._base import LLMResult, ProviderError, RetryableError

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _to_gemini(messages: list[dict]) -> tuple[str, list[dict]]:
    """Split out a system instruction and map roles to Gemini's schema."""
    system_parts: list[str] = []
    contents: list[dict] = []
    for m in messages:
        role = m["role"]
        if role == "system":
            system_parts.append(m["content"])
            continue
        g_role = "model" if role == "assistant" else "user"
        contents.append({"role": g_role, "parts": [{"text": m["content"]}]})
    return "\n\n".join(system_parts), contents


def complete(messages: list[dict], schema, s: Settings, timeout: int = 60) -> LLMResult:
    url = ENDPOINT.format(model=s.gemini_model)
    system_txt, contents = _to_gemini(messages)
    body: dict = {"contents": contents}
    if system_txt:
        body["systemInstruction"] = {"parts": [{"text": system_txt}]}
    if schema is not None:
        body["generationConfig"] = {"responseMimeType": "application/json"}

    try:
        r = requests.post(url, params={"key": s.gemini_api_key}, json=body, timeout=timeout)
    except requests.RequestException as e:
        raise RetryableError(0, f"network: {e}")

    if r.status_code == 429 or r.status_code >= 500:
        raise RetryableError(r.status_code, r.text[:300])
    if r.status_code >= 400:
        raise ProviderError(r.status_code, r.text[:300])

    data = r.json()
    try:
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts)
    except (KeyError, IndexError):
        # Safety block or empty candidate — treat as this provider failing.
        raise ProviderError(200, f"no usable candidate: {json.dumps(data)[:300]}")

    um = data.get("usageMetadata", {})
    return LLMResult(
        text=text,
        provider="gemini",
        model=s.gemini_model,
        tokens_in=um.get("promptTokenCount", 0),
        tokens_out=um.get("candidatesTokenCount", 0),
        served_local=False,
    )
