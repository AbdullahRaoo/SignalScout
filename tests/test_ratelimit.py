"""Honouring a provider's stated retry-after."""

from __future__ import annotations

import pytest

from signalscout.config import Settings
from signalscout.llm import LLM
from signalscout.llm._base import LLMResult, RetryableError
from signalscout.llm import provider as provider_mod
from signalscout.llm.ratelimit import parse_retry_after


@pytest.mark.parametrize("headers,body,expected", [
    ({"retry-after": "7"}, "", 7.0),
    ({"Retry-After": "12.5"}, "", 12.5),
    ({}, "Rate limit reached. Please try again in 6.394s", 6.394),
    ({}, "Please try again in 1m12s", 72.0),
    ({"x-ratelimit-reset-tokens": "220ms"}, "", 0.22),
    ({"x-ratelimit-reset-requests": "1m26.4s"}, "", 86.4),
    ({}, "no hint here", None),
])
def test_parse_retry_after(headers, body, expected):
    got = parse_retry_after(headers, body)
    if expected is None:
        assert got is None
    else:
        assert got == pytest.approx(expected, rel=1e-3)


def test_retry_waits_the_server_stated_duration(monkeypatch):
    """A 12k-tokens/minute bucket needs ~seconds, not 0.8s of backoff."""
    slept: list[float] = []
    state = {"n": 0}

    def groq(m, sc, s):
        state["n"] += 1
        if state["n"] == 1:
            raise RetryableError(429, "Please try again in 9s", retry_after=9.0)
        return LLMResult(text="ok", provider="groq", model="q")

    monkeypatch.setattr(provider_mod, "_ADAPTERS", {"groq": groq})
    monkeypatch.setattr(provider_mod.time, "sleep", lambda d: slept.append(d))

    llm = LLM(settings=Settings(gemini_api_key="", groq_api_key="q", cerebras_api_key=""),
              max_retries=2)
    res = llm.complete([{"role": "user", "content": "x"}], tier="judgment")
    assert res.provider == "groq"
    assert slept and 9.0 <= slept[0] <= 9.4  # server's wait, plus small jitter


def test_backoff_is_capped(monkeypatch):
    slept: list[float] = []

    def groq(m, sc, s):
        raise RetryableError(429, "later", retry_after=9999.0)

    monkeypatch.setattr(provider_mod, "_ADAPTERS", {"groq": groq})
    monkeypatch.setattr(provider_mod.time, "sleep", lambda d: slept.append(d))

    llm = LLM(settings=Settings(gemini_api_key="", groq_api_key="q", cerebras_api_key=""),
              max_retries=1)
    with pytest.raises(Exception):
        llm.complete([{"role": "user", "content": "x"}], tier="judgment")
    assert all(d <= provider_mod.MAX_BACKOFF_S + 0.4 for d in slept)
