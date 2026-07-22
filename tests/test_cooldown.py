"""A quota-exhausted provider is skipped for the rest of the run."""

from __future__ import annotations

from signalscout.config import Settings
from signalscout.llm import LLM
from signalscout.llm._base import LLMResult, RetryableError
from signalscout.llm import provider as provider_mod

QUOTA_MSG = ('{"error":{"code":429,"message":"You exceeded your current quota, '
             'please check your plan and billing details."}}')


def _settings() -> Settings:
    return Settings(gemini_api_key="g", groq_api_key="q", cerebras_api_key="")


def test_quota_429_cools_provider_and_stops_retrying(monkeypatch):
    calls: list[str] = []

    def gemini(m, sc, s):
        calls.append("gemini")
        raise RetryableError(429, QUOTA_MSG)

    def groq(m, sc, s):
        calls.append("groq")
        return LLMResult(text="ok", provider="groq", model="q")

    monkeypatch.setattr(provider_mod, "_ADAPTERS", {"gemini": gemini, "groq": groq})
    llm = LLM(settings=_settings(), max_retries=2)

    first = llm.complete([{"role": "user", "content": "a"}], tier="judgment")
    assert first.provider == "groq"
    # Quota errors must not burn the retry budget.
    assert calls.count("gemini") == 1

    second = llm.complete([{"role": "user", "content": "b"}], tier="judgment")
    assert second.provider == "groq"
    # Gemini is cooled down, so it is not attempted again at all.
    assert calls.count("gemini") == 1


def test_non_quota_429_still_retries(monkeypatch):
    """A plain rate-limit (not a daily quota) is worth backing off and retrying."""
    calls: list[str] = []

    def gemini(m, sc, s):
        calls.append("gemini")
        raise RetryableError(429, "too many requests, slow down")

    monkeypatch.setattr(provider_mod, "_ADAPTERS", {
        "gemini": gemini,
        "groq": lambda m, sc, s: LLMResult(text="ok", provider="groq", model="q"),
    })
    llm = LLM(settings=_settings(), max_retries=2)
    llm.complete([{"role": "user", "content": "a"}], tier="judgment")
    assert calls.count("gemini") == 3  # initial + 2 retries


def test_all_cooled_falls_back_to_trying_anyway(monkeypatch):
    """If every provider is cooled, try again rather than refusing outright."""
    monkeypatch.setattr(provider_mod, "_ADAPTERS", {
        "gemini": lambda m, sc, s: LLMResult(text="ok", provider="gemini", model="g"),
        "groq": lambda m, sc, s: LLMResult(text="ok", provider="groq", model="q"),
    })
    llm = LLM(settings=_settings())
    llm._cooled = {"gemini", "groq"}
    res = llm.complete([{"role": "user", "content": "a"}], tier="judgment")
    assert res.provider == "gemini"
