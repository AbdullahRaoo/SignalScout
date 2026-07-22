"""Deterministic scoring arithmetic and the zero-citation rule."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from signalscout.models import ProductLineMatch, Signal
from signalscout.pipeline.scoring import CompanyFacts, score_fit


def _iso(days_ago: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()


def _sig(i: int, summary: str, days_ago: int = 5, url: str = "") -> Signal:
    return Signal(
        id=i, type="hiring", summary=summary,
        observed_date=_iso(days_ago),
        source_url=url or f"https://example.com/job/{i}",
        confidence="high",
    )


def _strong_case():
    signals = [
        _sig(0, "Hiring a test engineer for 5G NR mmWave validation", 5),
        _sig(1, "Posting for a validation engineer on DDR5 signal integrity", 10),
        _sig(2, "Announced a new fab and is hiring a characterization engineer", 20),
    ]
    matches = [
        ProductLineMatch(keysight_line="Wireless test", why="5G", evidence_signal_ids=[0], strength=0.9),
        ProductLineMatch(keysight_line="Digital & protocol test", why="DDR5", evidence_signal_ids=[1], strength=0.8),
        ProductLineMatch(keysight_line="Semiconductor test", why="fab", evidence_signal_ids=[2], strength=0.7),
    ]
    facts = CompanyFacts(headcount=5000, headcount_source_url="https://en.wikipedia.org/wiki/Acme")
    return signals, matches, facts


# ---- arithmetic -----------------------------------------------------------

def test_strong_company_scores_tier_a():
    res = score_fit(*_strong_case())
    b = res.fit.breakdown
    assert b.signal_recency == 25          # newest signal is 5 days old
    assert b.product_line_match == 26      # 3 distinct supported areas
    assert b.buying_intent == 25           # >=4 distinct intent terms
    assert b.company_scale == 15           # 5,000 headcount
    assert res.fit.total == 91
    assert res.fit.tier == "A"
    assert res.abstentions == []


def test_subscores_never_exceed_caps():
    res = score_fit(*_strong_case())
    b = res.fit.breakdown
    assert b.signal_recency <= 25 and b.product_line_match <= 30
    assert b.buying_intent <= 25 and b.company_scale <= 20


def test_recency_decays_with_age():
    signals = [_sig(0, "Hiring a test engineer for 5G NR", days_ago=200)]
    matches = [ProductLineMatch(keysight_line="Wireless test", why="5G", evidence_signal_ids=[0])]
    res = score_fit(signals, matches, CompanyFacts(headcount=100, headcount_source_url="https://x.com/a"))
    assert res.fit.breakdown.signal_recency == 7  # 180-365 day bucket


def test_signal_older_than_a_year_scores_zero_recency():
    signals = [_sig(0, "Hiring a test engineer for 5G NR", days_ago=500)]
    matches = [ProductLineMatch(keysight_line="Wireless test", why="5G", evidence_signal_ids=[0])]
    res = score_fit(signals, matches, CompanyFacts(headcount=100, headcount_source_url="https://x.com/a"))
    assert res.fit.breakdown.signal_recency == 0


# ---- the zero-citation rule ----------------------------------------------

def test_uncited_scale_is_zeroed():
    signals, matches, _ = _strong_case()
    # headcount known but with no source URL -> must not earn points
    res = score_fit(signals, matches, CompanyFacts(headcount=99_000, headcount_source_url=""))
    assert res.fit.breakdown.company_scale == 0
    assert any("company_scale" in a for a in res.abstentions)


def test_two_unsupported_subscores_force_insufficient_evidence():
    # A signal with no URL cannot support anything.
    signals = [Signal(id=0, type="website", summary="Company exists",
                      observed_date=None, source_url="", confidence="low")]
    res = score_fit(signals, [], CompanyFacts())
    assert res.fit.tier == "insufficient_evidence"
    assert res.fit.total == 0
    assert "refusing to assign a fit tier" in res.abstentions[0]


def test_nothing_screened_abstains_rather_than_scoring_c():
    """No documents read -> we genuinely cannot tell."""
    res = score_fit([], [], CompanyFacts(), screened_docs=0)
    assert res.fit.tier == "insufficient_evidence"


def test_many_screened_with_no_signals_is_a_confident_tier_c():
    """Plenty read, nothing relevant found -> a finding, not a gap.

    This is what separates a restaurant chain (we read 12 postings about
    kitchen staff) from a company we simply could not find data for.
    """
    facts = CompanyFacts(headcount=6000, headcount_source_url="https://en.wikipedia.org/wiki/X")
    res = score_fit([], [], facts, screened_docs=12)
    assert res.fit.tier == "C"
    assert "found no test & measurement signals" in res.abstentions[0]
    assert res.fit.breakdown.company_scale == 15  # cited scale still counts


def test_product_match_without_evidence_ids_is_unsupported():
    signals = [_sig(0, "Generic corporate announcement", 5)]
    # match claims a line but cites no signal -> no support
    matches = [ProductLineMatch(keysight_line="Quantum", why="vibes", evidence_signal_ids=[])]
    res = score_fit(signals, matches, CompanyFacts(headcount=500,
                                                   headcount_source_url="https://x.com/a"))
    assert res.fit.breakdown.product_line_match == 0
    assert any("product_line_match" in a for a in res.abstentions)


def test_match_citing_nonexistent_signal_id_is_unsupported():
    signals = [_sig(0, "Hiring a test engineer", 5)]
    matches = [ProductLineMatch(keysight_line="Quantum", why="x", evidence_signal_ids=[42])]
    res = score_fit(signals, matches, CompanyFacts(headcount=500,
                                                   headcount_source_url="https://x.com/a"))
    assert res.fit.breakdown.product_line_match == 0


def test_tier_boundaries():
    """B starts at 45, A starts at 70."""
    signals = [_sig(0, "Hiring a test engineer for 5G NR mmWave", 5)]
    matches = [ProductLineMatch(keysight_line="Wireless test", why="5G", evidence_signal_ids=[0])]
    facts = CompanyFacts(headcount=300, headcount_source_url="https://x.com/a")
    res = score_fit(signals, matches, facts)
    # 25 recency + 12 one-area + intent + 10 scale
    assert res.fit.tier in {"B", "A"}
    assert res.fit.total == sum([
        res.fit.breakdown.signal_recency, res.fit.breakdown.product_line_match,
        res.fit.breakdown.buying_intent, res.fit.breakdown.company_scale,
    ])
