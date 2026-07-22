"""Shared types for provider adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

Message = dict[str, str]  # {"role": "system|user|assistant", "content": "..."}


class LLMError(Exception):
    """Base class — a call could not be served by any provider."""


class RetryableError(LLMError):
    """429 / 5xx / network — worth a backoff-retry, then failover.

    `retry_after` is the server's own stated wait in seconds when it gives one.
    Token-per-minute buckets need tens of seconds, which exponential backoff
    from a sub-second base will never reach, so we honour the server instead of
    guessing.
    """

    def __init__(self, status: int, message: str, ratelimit: Optional[dict] = None,
                 retry_after: Optional[float] = None):
        super().__init__(f"[{status}] {message}")
        self.status = status
        self.ratelimit = ratelimit or {}
        self.retry_after = retry_after


class ProviderError(LLMError):
    """4xx auth/bad-request — no point retrying this provider; failover now."""

    def __init__(self, status: int, message: str):
        super().__init__(f"[{status}] {message}")
        self.status = status


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    served_local: bool = False
    local_tok_s: Optional[float] = None
    ratelimit: dict = field(default_factory=dict)
    data: Any = None  # parsed pydantic instance when a schema was supplied
