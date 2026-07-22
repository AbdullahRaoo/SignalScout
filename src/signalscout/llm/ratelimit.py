"""Work out how long a provider wants us to wait after a 429."""

from __future__ import annotations

import re

# e.g. Groq: "Please try again in 6.394s", "try again in 1m12s"
_MSG_RE = re.compile(r"try again in\s+(?:(\d+)m)?([\d.]+)s", re.I)


def parse_retry_after(headers: dict | None, body: str = "") -> float | None:
    """Return the server's requested wait in seconds, if it stated one."""
    headers = headers or {}
    for key in ("retry-after", "Retry-After", "x-ratelimit-reset-tokens",
                "x-ratelimit-reset-requests"):
        raw = headers.get(key) or headers.get(key.lower())
        if not raw:
            continue
        seconds = _as_seconds(str(raw))
        if seconds is not None:
            return seconds

    m = _MSG_RE.search(body or "")
    if m:
        minutes = float(m.group(1) or 0)
        return minutes * 60 + float(m.group(2))
    return None


def _as_seconds(raw: str) -> float | None:
    """Accept plain seconds ('7') or Groq's duration strings ('1m12.5s', '220ms')."""
    raw = raw.strip()
    try:
        return float(raw)
    except ValueError:
        pass
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?", raw)
    if m and (m.group(1) or m.group(2)):
        return float(m.group(1) or 0) * 60 + float(m.group(2) or 0)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)ms", raw)
    if m:
        return float(m.group(1)) / 1000
    return None
