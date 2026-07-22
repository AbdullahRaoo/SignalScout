"""Pydantic models for every boundary in the system.

These mirror the JSON brief contract in the build spec (§4). They are the single
source of truth: collectors, the LLM extraction step, scoring, and the UI all
speak these types.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

SignalType = Literal["hiring", "news", "filing", "website"]
Confidence = Literal["high", "medium", "low"]
Tier = Literal["A", "B", "C", "insufficient_evidence"]
ReviewStatus = Literal["pending", "approved", "rejected", "edited"]


class Signal(BaseModel):
    """One observed, source-backed fact about a company."""

    id: int = -1  # assigned deterministically after extraction
    type: SignalType
    summary: str = Field(..., description="One sentence, our words — not the source's.")
    observed_date: Optional[str] = None  # ISO-8601 or null
    source_url: str
    confidence: Confidence = "medium"


class ProductLineMatch(BaseModel):
    keysight_line: str
    why: str = Field(..., description="Which signals imply this line.")
    evidence_signal_ids: list[int] = Field(default_factory=list)
    strength: float = 0.0  # 0.0–1.0


class FitBreakdown(BaseModel):
    signal_recency: int = 0  # 0–25
    product_line_match: int = 0  # 0–30
    buying_intent: int = 0  # 0–25
    company_scale: int = 0  # 0–20


class FitScore(BaseModel):
    total: int = 0
    tier: Tier = "insufficient_evidence"
    breakdown: FitBreakdown = Field(default_factory=FitBreakdown)


class RecommendedAction(BaseModel):
    next_best_action: str = ""
    discovery_questions: list[str] = Field(default_factory=list)
    draft_outreach: str = ""  # <=120 words, references a specific cited signal


class RunStats(BaseModel):
    latency_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    provider_used: str = ""
    cache_hits: int = 0
    # §12 instrumentation — the headline "N cloud calls per brief" numbers
    local_calls: int = 0
    remote_calls: int = 0
    local_tok_s: Optional[float] = None
    cache_hit: bool = False


class Brief(BaseModel):
    company: str
    resolved_domain: str = ""
    run_id: str
    generated_at: str  # ISO-8601
    signals: list[Signal] = Field(default_factory=list)
    product_line_matches: list[ProductLineMatch] = Field(default_factory=list)
    fit_score: FitScore = Field(default_factory=FitScore)
    recommended_action: RecommendedAction = Field(default_factory=RecommendedAction)
    abstentions: list[str] = Field(default_factory=list)
    run_stats: RunStats = Field(default_factory=RunStats)
    review_status: ReviewStatus = "pending"
