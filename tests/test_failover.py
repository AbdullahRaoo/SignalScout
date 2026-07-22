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


def _tracked_adapters(calls):
    def track(name):
        def _fn(m, sc, s):
            calls.append(name)
            return _ok(name)
        return _fn
    return {n: track(n) for n in ("ollama", "gemini", "groq", "cerebras")}


def _laptop_settings() -> Settings:
    s = Settings(gemini_api_key="g", groq_api_key="q", cerebras_api_key="c")
    object.__setattr__(s, "runtime_profile", "laptop")
    return s


def test_extraction_prefers_local_when_ollama_is_up(patch_adapters, monkeypatch):
    calls: list[str] = []
    patch_adapters(_tracked_adapters(calls))
    monkeypatch.setattr(provider_mod.ollama, "reachable", lambda s, timeout=1.5: True)

    llm = LLM(settings=_laptop_settings())
    res = llm.complete([{"role": "user", "content": "hi"}], tier="extraction")
    assert res.provider == "ollama"
    assert calls == ["ollama"]


def test_extraction_falls_back_to_cloud_when_ollama_is_down(patch_adapters, monkeypatch):
    """A machine with no GPU must still produce a brief — and must not waste
    a failed local call on every single document."""
    calls: list[str] = []
    patch_adapters(_tracked_adapters(calls))
    monkeypatch.setattr(provider_mod.ollama, "reachable", lambda s, timeout=1.5: False)

    llm = LLM(settings=_laptop_settings())
    res = llm.complete([{"role": "user", "content": "hi"}], tier="extraction")
    assert res.provider == "gemini"
    assert "ollama" not in calls


def test_local_probe_runs_once_per_instance(patch_adapters, monkeypatch):
    calls: list[str] = []
    probes = {"n": 0}
    patch_adapters(_tracked_adapters(calls))

    def _probe(s, timeout=1.5):
        probes["n"] += 1
        return False

    monkeypatch.setattr(provider_mod.ollama, "reachable", _probe)
    llm = LLM(settings=_laptop_settings())
    for _ in range(3):
        llm.complete([{"role": "user", "content": "hi"}], tier="extraction")
    assert probes["n"] == 1
