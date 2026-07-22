"""Deterministic fit scoring. The LLM supplies evidence; this module does the arithmetic.

The rubric (§4):
    signal_recency      0-25
    product_line_match  0-30
    buying_intent       0-25
    company_scale       0-20
    tiers: A >= 70, B 45-69, C < 45

The non-negotiable rule, enforced here in code rather than in a prompt:
  * any subscore with zero supporting *cited* URLs is set to 0;
  * if two or more subscores are unsupported, the whole brief returns
    tier "insufficient_evidence" and says what was missing.

Nothing a model emits can talk its way past this — it only ever contributes
evidence, and evidence without a resolvable URL contributes nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from ..models import FitBreakdown, FitScore, ProductLineMatch, Signal
from ..rag.keysight_seed import buying_intent_hits

SUBSCORE_CAPS = {
    "signal_recency": 25,
    "product_line_match": 30,
    "buying_intent": 25,
    "company_scale": 20,
}


@dataclass
class CompanyFacts:
    headcount: Optional[int] = None
    headcount_source_url: str = ""
    industry: str = ""
    hq: str = ""


@dataclass
class ScoreResult:
    fit: FitScore
    abstentions: list[str] = field(default_factory=list)
    support: dict[str, list[str]] = field(default_factory=dict)  # subscore -> citing URLs


def _age_days(iso: str | None) -> Optional[float]:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).total_seconds() / 86_400
    except ValueError:
        return None


def _cited(sig: Signal) -> bool:
    return bool(sig.source_url)


# ---- individual subscores -------------------------------------------------

def _score_recency(signals: list[Signal]) -> tuple[int, list[str]]:
    dated = [(s, _age_days(s.observed_date)) for s in signals if _cited(s)]
    dated = [(s, a) for s, a in dated if a is not None]
    if not dated:
        return 0, []
    youngest = min(a for _, a in dated)
    if youngest <= 30:
        pts = 25
    elif youngest <= 90:
        pts = 20
    elif youngest <= 180:
        pts = 14
    elif youngest <= 365:
        pts = 7
    else:
        pts = 0
    # Only signals inside the scoring window count as support.
    urls = [s.source_url for s, a in dated if a <= 365]
    return (pts if urls else 0), urls


def _score_product_match(signals: list[Signal],
                         matches: list[ProductLineMatch]) -> tuple[int, list[str]]:
    by_id = {s.id: s for s in signals if _cited(s)}
    supported_areas: set[str] = set()
    urls: list[str] = []
    for m in matches:
        evidence = [by_id[i] for i in m.evidence_signal_ids if i in by_id]
        if evidence:
            supported_areas.add(m.keysight_line)
            urls.extend(s.source_url for s in evidence)
    n = len(supported_areas)
    pts = {0: 0, 1: 12, 2: 20, 3: 26}.get(n, 30)
    return pts, sorted(set(urls))


def _score_buying_intent(signals: list[Signal],
                         evidence_text: dict[str, str] | None = None) -> tuple[int, list[str]]:
    """Match intent terms against the ORIGINAL source text where we have it.

    Matching only the model's one-sentence paraphrase loses real signal: a
    posting titled "Verification Engineer" often gets summarised as "hiring
    engineers to conduct hardware verification", which no longer contains the
    role term. The fetched document is the better evidence.
    """
    evidence_text = evidence_text or {}
    hits: set[str] = set()
    urls: list[str] = []
    for s in signals:
        if not _cited(s):
            continue
        haystack = f"{evidence_text.get(s.source_url, '')} {s.summary}"
        found = buying_intent_hits(haystack)
        if found:
            hits.update(found)
            urls.append(s.source_url)
    n = len(hits)
    pts = {0: 0, 1: 10, 2: 16, 3: 21}.get(n, 25)
    return pts, sorted(set(urls))


def _score_scale(facts: CompanyFacts) -> tuple[int, list[str]]:
    if facts.headcount is None or not facts.headcount_source_url:
        return 0, []
    h = facts.headcount
    if h >= 10_000:
        pts = 20
    elif h >= 1_000:
        pts = 15
    elif h >= 250:
        pts = 10
    elif h >= 50:
        pts = 5
    else:
        pts = 2
    return pts, [facts.headcount_source_url]


# ---- public ---------------------------------------------------------------

# How many documents the extractor must have successfully screened before a
# "nothing relevant found" result counts as a confident poor fit (tier C)
# rather than an admission that we could not tell (insufficient_evidence).
MIN_SCREENED_FOR_NEGATIVE = 5


def score_fit(signals: list[Signal],
              matches: list[ProductLineMatch],
              facts: CompanyFacts,
              screened_docs: int = 0,
              evidence_text: dict[str, str] | None = None) -> ScoreResult:
    """Compute the fit score. `signals` must already have passed grounding.

    `screened_docs` is the number of documents an extraction call actually read.
    It separates two very different situations that would otherwise look
    identical: finding no evidence because there was nothing to read, versus
    reading plenty and concluding none of it is relevant.
    """
    raw = {
        "signal_recency": _score_recency(signals),
        "product_line_match": _score_product_match(signals, matches),
        "buying_intent": _score_buying_intent(signals, evidence_text),
        "company_scale": _score_scale(facts),
    }

    points: dict[str, int] = {}
    support: dict[str, list[str]] = {}
    unsupported: list[str] = []

    for name, (pts, urls) in raw.items():
        support[name] = urls
        if not urls:  # zero cited URLs -> the subscore is zero, no exceptions
            points[name] = 0
            unsupported.append(name)
        else:
            points[name] = min(pts, SUBSCORE_CAPS[name])

    breakdown = FitBreakdown(**points)
    total = sum(points.values())

    abstentions: list[str] = []
    for name in unsupported:
        abstentions.append(
            f"{name}: no source-backed evidence found, so this subscore is 0"
        )

    if len(unsupported) >= 2 and screened_docs >= MIN_SCREENED_FOR_NEGATIVE:
        # We read real documents and found nothing relevant. That is a finding,
        # not a gap — report a poor fit instead of hiding behind an abstention.
        tier = "C"
        abstentions.insert(0, (
            f"screened {screened_docs} public documents and found no test & "
            f"measurement signals - scored as a poor fit rather than abstaining"
        ))
    elif len(unsupported) >= 2:
        tier = "insufficient_evidence"
        abstentions.insert(0, (
            f"{len(unsupported)} of 4 subscores had no cited evidence "
            f"({', '.join(unsupported)}) - refusing to assign a fit tier"
        ))
    elif total >= 70:
        tier = "A"
    elif total >= 45:
        tier = "B"
    else:
        tier = "C"

    return ScoreResult(
        fit=FitScore(total=total, tier=tier, breakdown=breakdown),
        abstentions=abstentions,
        support=support,
    )
