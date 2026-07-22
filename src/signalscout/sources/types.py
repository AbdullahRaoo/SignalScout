"""Shared types for collectors."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

RawSourceType = Literal["hiring", "news", "filing", "website"]


class RawDoc(BaseModel):
    """A single fetched document, before LLM normalisation into a Signal."""

    source_type: RawSourceType
    title: str
    url: str
    text: str = ""
    published: Optional[str] = None  # ISO-8601 when known
    origin: str = ""  # e.g. "greenhouse", "lever", "google_news"
    fetched_at: str = ""
    from_cache: bool = False
    extra: dict = Field(default_factory=dict)
