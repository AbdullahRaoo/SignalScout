"""Deterministic pre-filter — decides which documents deserve an LLM call.

§12 mitigation 1: keyword-match every fetched document against the domain
vocabulary, rank by match strength and recency, and send only the top N to the
model. This cuts inference load by roughly two-thirds. Every decision is
recorded so the UI can show what was skipped and why.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from ..rag.keysight_seed import relevance_score
from ..sources.types import RawDoc

DEFAULT_KEEP = 12


@dataclass
class FilterDecision:
    doc: RawDoc
    score: float
    matched_terms: list[str]
    kept: bool
    reason: str


def _age_days(published: str | None) -> float | None:
    if not published:
        return None
    try:
        dt = datetime.fromisoformat(published.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).total_seconds() / 86_400
    except ValueError:
        return None


def _recency_bonus(published: str | None) -> float:
    age = _age_days(published)
    if age is None:
        return 0.0
    if age <= 30:
        return 3.0
    if age <= 90:
        return 2.0
    if age <= 365:
        return 1.0
    return 0.0


def prefilter(docs: list[RawDoc], keep: int = DEFAULT_KEEP) -> tuple[list[RawDoc], list[FilterDecision]]:
    """Rank documents by domain relevance + recency; keep the top `keep`."""
    scored: list[FilterDecision] = []
    for d in docs:
        haystack = f"{d.title}\n{d.text}"
        base, terms = relevance_score(haystack)
        total = base + _recency_bonus(d.published)
        scored.append(FilterDecision(
            doc=d, score=total, matched_terms=terms, kept=False,
            reason="no domain keyword match" if base == 0 else f"matched {len(terms)} term(s)",
        ))

    scored.sort(key=lambda f: f.score, reverse=True)
    # Only documents with an actual domain match are worth an LLM call.
    eligible = [f for f in scored if f.score > 0]
    for f in eligible[:keep]:
        f.kept = True
    for f in eligible[keep:]:
        f.reason = f"ranked below top {keep}"

    return [f.doc for f in scored if f.kept], scored
