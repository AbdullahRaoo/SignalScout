"""Map observed signals to Keysight solution areas, grounded in the RAG index.

The model may only cite signal ids that actually exist and may only name a
solution area that exists in the index — both are validated in code afterwards.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..llm import LLM, LLMError
from ..models import ProductLineMatch, Signal
from ..rag.keysight_seed import PRODUCT_LINES
from ..rag.retrieve import retrieve_solution_context

VALID_AREAS = set(PRODUCT_LINES) | {"Network & datacenter test"}


class _Mapped(BaseModel):
    keysight_line: str
    why: str
    evidence_signal_ids: list[int] = Field(default_factory=list)
    strength: float = 0.5


class _Mapping(BaseModel):
    matches: list[_Mapped] = Field(default_factory=list)


SYSTEM = (
    "You map a company's observed signals onto a test & measurement vendor's "
    "solution areas. Use ONLY the solution areas listed in the provided context. "
    "Every match MUST cite the ids of the specific signals that justify it; a "
    "match you cannot tie to a signal id must be omitted entirely. Do not invent "
    "product names, specifications, pricing or roadmap. Return JSON only."
)


def map_to_product_lines(llm: LLM, signals: list[Signal]) -> tuple[list[ProductLineMatch], list[str]]:
    if not signals:
        return [], ["mapping: no signals to map"]

    # Retrieve per signal and union the results. A single concatenated query
    # blurs 12 different signals into one muddled embedding and can hide the
    # most relevant area entirely (a defence company retrieving no aerospace
    # chunk, for example).
    seen: set[str] = set()
    context_lines: list[str] = []
    for s in signals[:12]:
        for c in retrieve_solution_context(s.summary, top_k=2):
            key = (c["solution_area"], c["text"][:60])
            if key in seen:
                continue
            seen.add(key)
            context_lines.append(f"- {c['solution_area']}: {c['text'][:220]}")

    # Always show the full menu of areas: retrieval supplies supporting detail,
    # it must not silently restrict what the model is allowed to choose.
    areas_txt = "\n".join(f"- {a}" for a in sorted(VALID_AREAS))
    context_txt = (f"Valid solution areas (choose only from these):\n{areas_txt}\n\n"
                   f"Supporting detail retrieved from the index:\n"
                   + ("\n".join(context_lines) or "(none retrieved)"))

    signals_txt = "\n".join(f"[{s.id}] ({s.type}) {s.summary}" for s in signals)

    prompt = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": (
            f"Solution area context:\n{context_txt}\n\n"
            f"Observed signals:\n{signals_txt}\n\n"
            "Return the solution areas this company plausibly needs, each citing "
            "evidence_signal_ids drawn from the list above."
        )},
    ]

    try:
        res = llm.complete(prompt, schema=_Mapping, tier="judgment")
    except LLMError as e:
        return [], [f"mapping: failed ({e})"]

    valid_ids = {s.id for s in signals}
    merged: dict[str, ProductLineMatch] = {}
    dropped = 0
    for m in (res.data.matches if res.data else []):
        area = m.keysight_line.strip()
        if area not in VALID_AREAS:
            dropped += 1
            continue
        ids = [i for i in m.evidence_signal_ids if i in valid_ids]
        if not ids:
            dropped += 1  # an uncited match earns nothing, so drop it here
            continue
        strength = max(0.0, min(1.0, m.strength))
        if area in merged:  # models sometimes emit the same area twice
            prev = merged[area]
            prev.evidence_signal_ids = sorted(set(prev.evidence_signal_ids) | set(ids))
            prev.strength = max(prev.strength, strength)
        else:
            merged[area] = ProductLineMatch(
                keysight_line=area,
                why=m.why.strip(),
                evidence_signal_ids=sorted(set(ids)),
                strength=strength,
            )

    out = sorted(merged.values(), key=lambda m: m.strength, reverse=True)

    notes = [f"mapping: {len(out)} solution areas matched"
             + (f", {dropped} dropped as uncited/unknown" if dropped else "")]
    return out, notes
