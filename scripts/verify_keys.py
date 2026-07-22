"""Verify each free-tier key works and demonstrate provider failover.

Run:  python scripts/verify_keys.py

Prints a per-provider health line (latency + any observed rate-limit headers),
then forces provider #1 to fail and shows the call transparently fail over to
the next provider — proving the demo won't die on a live 429.
"""

from __future__ import annotations

import pathlib
import sys
from dataclasses import replace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:  # Windows consoles default to cp1252; force UTF-8 so output never crashes.
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

from signalscout.config import settings  # noqa: E402
from signalscout.llm import LLM, LLMError  # noqa: E402

PING = [{"role": "user", "content": "Reply with only the single word: OK"}]


def _check(provider: str) -> None:
    llm = LLM(disabled={p for p in ("gemini", "groq", "cerebras", "ollama") if p != provider})
    try:
        res = llm.complete(PING, tier="judgment")
        limits = ", ".join(f"{k}={v}" for k, v in res.ratelimit.items()) or "n/a"
        print(f"  {provider:9s} — OK  {res.latency_ms:>5d}ms  model={res.model}  "
              f"tokens={res.tokens_in}/{res.tokens_out}  ratelimit[{limits}]")
    except LLMError as e:
        print(f"  {provider:9s} — FAIL  {e}")


def main() -> None:
    print(f"\nSignalScout key check — profile={settings.runtime_profile}\n")
    print("Configured providers:")
    for p in ("gemini", "groq", "cerebras"):
        print(f"  {p:9s}: {'key present' if settings.has(p) else 'no key'}")
    print("  ollama   : checked by reachability at call time\n")

    print("Live provider health:")
    for p in ("gemini", "groq", "cerebras"):
        if settings.has(p):
            _check(p)

    print("\nFailover demo — forcing Gemini to fail, expecting the next provider to serve:")
    broken = replace(settings, gemini_api_key="INVALID-KEY-TO-FORCE-FAILOVER")
    llm = LLM(settings=broken)
    try:
        res = llm.complete(PING, tier="judgment")
        print(f"  served by -> {res.provider} ({res.model}) in {res.latency_ms}ms  [OK] failover works")
    except LLMError as e:
        print(f"  all providers failed: {e}")

    print("\nSee logs/ for the JSONL trace of every attempt (including the forced failure).\n")


if __name__ == "__main__":
    main()
