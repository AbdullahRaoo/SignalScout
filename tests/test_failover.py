"""Provider failover behaviour — no network, adapters are stubbed."""

from __future__ import annotations

import pytest

from signalscout.config import Settings
from signalscout.llm import LLM, LLMError
from signalscout.llm._base import LLMResult, ProviderError, RetryableError
from signalscout.llm import provider as provider_mod


def _settings() -> Settings:
    return Settings(gemini_api_key="g", groq_api_key="q", cerebras_api_key="c")


def _ok(name: str) -> LLMResult:
    return LLMResult(text="OK", provider=name, model=f"{name}-model")


@pytest.fixture
def patch_adapters(monkeypatch):
    def _apply(mapping):
        monkeypatch.setattr(provider_mod, "_ADAPTERS", mapping)
    return _apply


def test_retryable_then_failover(patch_adapters):
    def gemini(msgs, schema, s):
        raise RetryableError(429, "quota exhausted")

    patch_adapters({
        "gemini": gemini,
        "groq": lambda m, sc, s: _ok("groq"),
        "cerebras": lambda m, sc, s: _ok("cerebras"),
    })
    llm = LLM(settings=_settings(), max_retries=1)
    res = llm.complete([{"role": "user", "content": "hi"}], tier="judgment")
    assert res.provider == "groq"


def test_fatal_error_skips_to_next(patch_adapters):
    def gemini(msgs, schema, s):
        raise ProviderError(400, "bad key")

    patch_adapters({
        "gemini": gemini,
        "groq": lambda m, sc, s: _ok("groq"),
        "cerebras": lambda m, sc, s: _ok("cerebras"),
    })
    llm = LLM(settings=_settings(), max_retries=2)
    res = llm.complete([{"role": "user", "content": "hi"}], tier="judgment")
    assert res.provider == "groq"


def test_all_providers_fail_raises(patch_adapters):
    def boom(msgs, schema, s):
        raise RetryableError(503, "down")

    patch_adapters({"gemini": boom, "groq": boom, "cerebras": boom})
    llm = LLM(settings=_settings(), max_retries=0)
    with pytest.raises(LLMError):
        llm.complete([{"role": "user", "content": "hi"}], tier="judgment")


def test_extraction_prefers_local_on_laptop(patch_adapters):
    calls = []

    def track(name):
        def _fn(m, sc, s):
            calls.append(name)
            return _ok(name)
        return _fn

    patch_adapters({
        "ollama": track("ollama"),
        "gemini": track("gemini"),
        "groq": track("groq"),
        "cerebras": track("cerebras"),
    })
    s = Settings(gemini_api_key="g", groq_api_key="q", cerebras_api_key="c")
    object.__setattr__(s, "runtime_profile", "laptop")
    llm = LLM(settings=s)
    res = llm.complete([{"role": "user", "content": "hi"}], tier="extraction")
    assert res.provider == "ollama"
    assert calls == ["ollama"]
