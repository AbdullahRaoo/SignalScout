"""Turn raw documents into normalised Signal objects.

Anti-hallucination design: the model never emits a URL or a date. It only
returns a document index plus its own one-sentence summary, and this module
attaches the source_url and observed_date from the fetched document's own
metadata. A fabricated citation is therefore structurally impossible.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..llm import LLM, LLMError
from ..models import Signal
from ..sources.types import RawDoc

MAX_DOC_CHARS = 1_200


class _Extracted(BaseModel):
    doc_index: int
    relevant: bool = True
    type: str = "hiring"
    summary: str = Field(..., description="One sentence in your own words.")
    confidence: str = "medium"


class _Batch(BaseModel):
    signals: list[_Extracted] = Field(default_factory=list)


SYSTEM = (
    "You are a GTM analyst for an electronic test & measurement vendor "
    "(oscilloscopes, network/protocol analysers, RF and semiconductor test). "
    "For each numbered document, decide whether it is evidence that the company "
    "is doing engineering work that could require test & measurement equipment. "
    "Summarise each relevant document in ONE sentence, in your own words. "
    "Never invent facts that are not in the document. If a document is routine "
    "(retail, hospitality, generic corporate roles) mark relevant=false. "
    "Return JSON only."
)


def _render(docs: list[RawDoc]) -> str:
    parts = []
    for i, d in enumerate(docs):
        body = (d.text or "")[:MAX_DOC_CHARS]
        parts.append(f"[{i}] type={d.source_type} title={d.title}\n{body}")
    return "\n\n".join(parts)


def extract_signals(llm: LLM, docs: list[RawDoc],
                    batch_size: int | None = None) -> tuple[list[Signal], list[str], int]:
    """Extract signals from documents.

    Returns (signals, notes, screened) where `screened` counts documents the
    model actually read. Zero signals out of many screened documents is a
    meaningful negative result; zero out of zero is not.
    """
    if not docs:
        return [], ["extraction: no documents to extract from"], 0

    # A small local model needs one doc at a time (8K context); a cloud model
    # with a large context window handles a batch far more cheaply.
    if batch_size is None:
        batch_size = 1 if llm.local_available() else 6

    signals: list[Signal] = []
    notes: list[str] = []
    next_id = 0
    screened = 0

    for start in range(0, len(docs), batch_size):
        window = docs[start:start + batch_size]
        prompt = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Documents:\n\n{_render(window)}"},
        ]
        try:
            res = llm.complete(prompt, schema=_Batch, tier="extraction")
        except LLMError as e:
            notes.append(f"extraction: batch {start // batch_size} failed ({e})")
            continue
        screened += len(window)  # only count documents a call actually read

        for item in (res.data.signals if res.data else []):
            if not item.relevant:
                continue
            if not (0 <= item.doc_index < len(window)):
                continue  # model referenced a document that does not exist
            doc = window[item.doc_index]
            if not doc.url:
                continue  # no citable URL -> not a usable signal
            signals.append(Signal(
                id=next_id,
                type=doc.source_type,          # from the fetch, not the model
                summary=item.summary.strip(),
                observed_date=doc.published,   # from the fetch, not the model
                source_url=doc.url,            # from the fetch, not the model
                confidence=item.confidence if item.confidence in ("high", "medium", "low") else "medium",
            ))
            next_id += 1

    notes.append(f"extraction: {len(signals)} signals from {screened} screened documents "
                 f"(batch_size={batch_size})")
    return signals, notes, screened
