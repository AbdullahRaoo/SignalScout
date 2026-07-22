"""Grounding check — drop any claim whose source_url does not resolve.

This runs after extraction and before scoring, so an unreachable citation can
never contribute points. The `contains_supporting_text` helper is reused by the
eval harness to compute citation validity.
"""

from __future__ import annotations

import re

from ..models import Signal
from ..sources.http import PoliteClient

_WORD_RE = re.compile(r"[a-z0-9]{4,}")


def url_resolves(client: PoliteClient, url: str) -> tuple[bool, str]:
    if not url:
        return False, "no url"
    res = client.get(url)
    if res.blocked_by_robots:
        return False, "blocked by robots.txt"
    if not res.ok:
        return False, res.error or f"HTTP {res.status}"
    return True, ""


def contains_supporting_text(page_text: str, summary: str, min_overlap: float = 0.3) -> bool:
    """Does the fetched page still support the summary?

    Exact substring matching is far too brittle for real pages (rendering,
    boilerplate, paraphrase), so we require a fraction of the summary's
    content words to appear on the page.
    """
    words = {w for w in _WORD_RE.findall(summary.lower())}
    if not words:
        return False
    page = page_text.lower()
    hits = sum(1 for w in words if w in page)
    return (hits / len(words)) >= min_overlap


def check_grounding(client: PoliteClient,
                    signals: list[Signal]) -> tuple[list[Signal], list[str]]:
    """Keep only signals whose source_url resolves. Returns (kept, abstentions)."""
    kept: list[Signal] = []
    abstentions: list[str] = []
    for s in signals:
        ok, why = url_resolves(client, s.source_url)
        if ok:
            kept.append(s)
        else:
            abstentions.append(
                f"dropped a {s.type} claim because its source did not resolve "
                f"({why}): {s.source_url}"
            )
    # ids must stay contiguous for the mapping step's citations to line up
    for new_id, s in enumerate(kept):
        s.id = new_id
    return kept, abstentions
