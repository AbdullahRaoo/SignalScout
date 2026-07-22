"""Schema-constrained output: validation, one repair retry, then failover."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from signalscout.config import Settings
from signalscout.llm import LLM, LLMError
from signalscout.llm._base import LLMResult
from signalscout.llm import provider as provider_mod


class Toy(BaseModel):
    name: str
    score: int


def _settings() -> Settings:
    return Settings(gemini_api_key="g", groq_api_key="q", cerebras_api_key="")


def test_valid_json_parses_into_data(monkeypatch):
    monkeypatch.setattr(provider_mod, "_ADAPTERS", {
        "gemini": lambda m, sc, s: LLMResult(text='{"name":"acme","score":7}', provider="gemini", model="g"),
        "groq": lambda m, sc, s: LLMResult(text="{}", provider="groq", model="q"),
    })
    llm = LLM(settings=_settings())
    res = llm.complete([{"role": "user", "content": "x"}], schema=Toy, tier="judgment")
    assert isinstance(res.data, Toy)
    assert res.data.name == "acme" and res.data.score == 7


def test_fenced_json_is_stripped(monkeypatch):
    monkeypatch.setattr(provider_mod, "_ADAPTERS", {
        "gemini": lambda m, sc, s: LLMResult(text='```json\n{"name":"acme","score":1}\n```', provider="gemini", model="g"),
        "groq": lambda m, sc, s: LLMResult(text="{}", provider="groq", model="q"),
    })
    llm = LLM(settings=_settings())
    res = llm.complete([{"role": "user", "content": "x"}], schema=Toy, tier="judgment")
    assert res.data.name == "acme"


def test_repair_retry_succeeds_on_second_try(monkeypatch):
    state = {"n": 0}

    def gemini(m, sc, s):
        state["n"] += 1
        if state["n"] == 1:
            return LLMResult(text='{"name":"acme"}', provider="gemini", model="g")  # missing score
        return LLMResult(text='{"name":"acme","score":5}', provider="gemini", model="g")

    monkeypatch.setattr(provider_mod, "_ADAPTERS", {
        "gemini": gemini,
        "groq": lambda m, sc, s: LLMResult(text="{}", provider="groq", model="q"),
    })
    llm = LLM(settings=_settings())
    res = llm.complete([{"role": "user", "content": "x"}], schema=Toy, tier="judgment")
    assert res.data.score == 5
    assert state["n"] == 2  # one original + one repair


def test_unrepairable_fails_over_to_next_provider(monkeypatch):
    monkeypatch.setattr(provider_mod, "_ADAPTERS", {
        "gemini": lambda m, sc, s: LLMResult(text="not json at all", provider="gemini", model="g"),
        "groq": lambda m, sc, s: LLMResult(text='{"name":"acme","score":3}', provider="groq", model="q"),
    })
    llm = LLM(settings=_settings())
    res = llm.complete([{"role": "user", "content": "x"}], schema=Toy, tier="judgment")
    assert res.provider == "groq" and res.data.score == 3
