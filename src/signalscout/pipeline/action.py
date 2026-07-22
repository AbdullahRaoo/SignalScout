"""Draft the recommended action, anchored to a specific cited signal."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..llm import LLM, LLMError
from ..models import FitScore, ProductLineMatch, RecommendedAction, Signal

MAX_OUTREACH_WORDS = 120


class _Draft(BaseModel):
    next_best_action: str = ""
    discovery_questions: list[str] = Field(default_factory=list)
    draft_outreach: str = ""


SYSTEM = (
    "You are a sales engineer at an electronic test & measurement vendor. "
    "Given evidence-backed signals about a company, propose the next best action, "
    "three discovery questions, and a short outreach message. The outreach must "
    "reference a specific observed signal and stay under 120 words. Never claim "
    "anything the signals do not support. Return JSON only."
)


def draft_action(llm: LLM,
                 company: str,
                 signals: list[Signal],
                 matches: list[ProductLineMatch],
                 fit: FitScore) -> tuple[RecommendedAction, list[str]]:
    if fit.tier == "insufficient_evidence":
        return RecommendedAction(
            next_best_action=(
                "Do not reach out yet - there is not enough source-backed evidence "
                "to justify a technical conversation. Re-run once the company "
                "publishes hiring or product signals."
            ),
            discovery_questions=[],
            draft_outreach="",
        ), ["action: withheld outreach because the brief abstained"]

    if not signals:
        return RecommendedAction(), ["action: no signals to act on"]

    signals_txt = "\n".join(f"[{s.id}] {s.summary} ({s.source_url})" for s in signals)
    matches_txt = "\n".join(
        f"- {m.keysight_line} (from signals {m.evidence_signal_ids})" for m in matches
    ) or "- none"

    prompt = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": (
            f"Company: {company}\nFit tier: {fit.tier} (score {fit.total})\n\n"
            f"Signals:\n{signals_txt}\n\nSolution areas:\n{matches_txt}"
        )},
    ]

    try:
        res = llm.complete(prompt, schema=_Draft, tier="judgment")
    except LLMError as e:
        return RecommendedAction(), [f"action: draft failed ({e})"]

    d = res.data or _Draft()
    notes: list[str] = []

    words = d.draft_outreach.split()
    if len(words) > MAX_OUTREACH_WORDS:
        d.draft_outreach = " ".join(words[:MAX_OUTREACH_WORDS]) + "..."
        notes.append(f"action: outreach truncated to {MAX_OUTREACH_WORDS} words")

    return RecommendedAction(
        next_best_action=d.next_best_action.strip(),
        discovery_questions=[q.strip() for q in d.discovery_questions[:3]],
        draft_outreach=d.draft_outreach.strip(),
    ), notes
