"""The single `LLM.complete()` interface with tiered routing and failover.

Routing (§6.1 + §12):
  tier="extraction" on the laptop profile → Ollama first, then cloud.
  tier="judgment" (and extraction on the cloud profile) → Gemini → Groq → Cerebras.

On 429/5xx: exponential backoff, then failover to the next provider. Structured
output is requested via schema-constrained prompting, validated with Pydantic,
with exactly one repair retry against the same provider before failing over.
"""

from __future__ import annotations

import json
import random
import re
import time
from dataclasses import replace
from typing import Optional

from pydantic import BaseModel, ValidationError

from ..config import Settings, settings as default_settings
from . import cerebras, gemini, groq, ollama
from ._base import LLMError, LLMResult, ProviderError, RetryableError
from .run_log import log_call

_ADAPTERS = {
    "gemini": gemini.complete,
    "groq": groq.complete,
    "cerebras": cerebras.complete,
    "ollama": ollama.complete,
}

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)

# Longest we will wait on a single 429 before giving up and failing over.
# Sized to clear a per-minute token bucket.
MAX_BACKOFF_S = 65.0


def _strip_fences(text: str) -> str:
    return _FENCE_RE.sub("", text).strip()


class LLM:
    def __init__(
        self,
        settings: Optional[Settings] = None,
        disabled: Optional[set[str]] = None,
        max_retries: int = 2,
    ):
        self.s = settings or default_settings
        self.disabled = set(disabled or [])
        self.max_retries = max_retries
        self._local_ok: Optional[bool] = None
        # Providers that have exhausted their quota this run. Retrying a
        # provider that is out of requests-per-day just burns wall-clock on
        # backoff before the inevitable failover, so we stop asking.
        self._cooled: set[str] = set()

    # ---- routing -------------------------------------------------------
    def local_available(self) -> bool:
        """Probe Ollama once per LLM instance and remember the answer.

        Without this we would attempt (and fail) a local call for every single
        document on a machine with no Ollama, which is both slow and misleading
        in the run log.
        """
        if self._local_ok is None:
            self._local_ok = (self.s.runtime_profile == "laptop"
                              and "ollama" not in self.disabled
                              and ollama.reachable(self.s))
        return self._local_ok

    def _chain(self, tier: str) -> list[str]:
        order = ["gemini", "groq", "cerebras"]
        if tier == "extraction" and self.local_available():
            order = ["ollama", *order]
        usable = [p for p in order if p not in self.disabled and self.s.has(p)]
        live = [p for p in usable if p not in self._cooled]
        # If everything is cooled down, try anyway rather than refusing outright —
        # a quota window may have rolled over.
        return live or usable

    # ---- prompt prep ---------------------------------------------------
    def _prep(self, messages: list[dict], schema: Optional[type[BaseModel]]) -> list[dict]:
        if schema is None:
            return messages
        schema_json = json.dumps(schema.model_json_schema())
        instruction = {
            "role": "system",
            "content": (
                "Respond with ONLY valid minified JSON — no prose, no markdown code fences. "
                "The JSON must conform exactly to this JSON schema:\n" + schema_json
            ),
        }
        return [instruction, *messages]

    # ---- one raw call --------------------------------------------------
    def _call(self, provider: str, messages: list[dict], schema) -> LLMResult:
        return _ADAPTERS[provider](messages, schema, self.s)

    # ---- public --------------------------------------------------------
    def complete(
        self,
        messages: list[dict],
        schema: Optional[type[BaseModel]] = None,
        tier: str = "judgment",
    ) -> LLMResult:
        chain = self._chain(tier)
        if not chain:
            raise LLMError(f"no providers configured for tier={tier}")

        prepared = self._prep(messages, schema)
        errors: list[str] = []

        for provider in chain:
            for attempt in range(self.max_retries + 1):
                t0 = time.perf_counter()
                try:
                    res = self._call(provider, prepared, schema)
                    res.latency_ms = int((time.perf_counter() - t0) * 1000)
                    if schema is not None:
                        res = self._validate_or_repair(provider, prepared, schema, res)
                    log_call({
                        "event": "ok", "provider": provider, "tier": tier,
                        "model": res.model, "latency_ms": res.latency_ms,
                        "tokens_in": res.tokens_in, "tokens_out": res.tokens_out,
                        "served_local": res.served_local,
                        "local_tok_s": res.local_tok_s, "attempt": attempt,
                    })
                    return res
                except RetryableError as e:
                    log_call({"event": "retryable", "provider": provider, "tier": tier,
                              "status": e.status, "attempt": attempt, "error": str(e)})
                    if e.status == 429 and "quota" in str(e).lower():
                        # Out of requests-per-day: stop trying this provider.
                        self._cooled.add(provider)
                        log_call({"event": "cooldown", "provider": provider,
                                  "tier": tier, "reason": "quota exhausted"})
                        errors.append(f"{provider}: {e}")
                        break
                    if attempt < self.max_retries:
                        # Honour the server's stated wait; a token-per-minute
                        # bucket needs tens of seconds, which exponential
                        # backoff from 0.8s would never reach.
                        delay = e.retry_after or (0.8 * (2 ** attempt))
                        time.sleep(min(delay, MAX_BACKOFF_S) + random.uniform(0, 0.3))
                        continue
                    errors.append(f"{provider}: {e}")
                except ProviderError as e:
                    log_call({"event": "fatal", "provider": provider, "tier": tier,
                              "status": e.status, "attempt": attempt, "error": str(e)})
                    errors.append(f"{provider}: {e}")
                break  # move to next provider

        raise LLMError("all providers failed: " + " | ".join(errors))

    # ---- schema validation with one repair retry -----------------------
    def _validate_or_repair(self, provider, messages, schema, res: LLMResult) -> LLMResult:
        cleaned = _strip_fences(res.text)
        try:
            res.data = schema.model_validate_json(cleaned)
            res.text = cleaned
            return res
        except ValidationError as first_err:
            repair = [
                *messages,
                {"role": "assistant", "content": res.text},
                {"role": "user", "content": (
                    "That response failed schema validation with:\n"
                    f"{first_err}\nReturn ONLY corrected valid JSON, nothing else."
                )},
            ]
            fixed = self._call(provider, repair, schema)
            cleaned = _strip_fences(fixed.text)
            try:
                fixed.data = schema.model_validate_json(cleaned)
                fixed.text = cleaned
                # carry combined token cost forward for honest accounting
                fixed.tokens_in += res.tokens_in
                fixed.tokens_out += res.tokens_out
                return fixed
            except ValidationError as second_err:
                raise ProviderError(200, f"schema validation failed after repair: {second_err}")


__all__ = ["LLM", "LLMError", "LLMResult", "RetryableError", "ProviderError"]
