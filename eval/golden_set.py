"""Hand-labelled golden set.

Every company here was checked to have a reachable public job board, so the
eval measures the agent's judgement rather than our slug guessing.

Labels are deliberately coarse. "AB" means a sales engineer should look at this
account; "C" means they should not. Splitting hairs between A and B would
measure prompt tuning, not usefulness.
"""

from __future__ import annotations

# (input, expected_label, why we labelled it that way)
TECHNICAL: list[tuple[str, str, str]] = [
    ("Anduril", "AB", "defence electronics: radar, EW, autonomous aircraft"),
    ("Astranis", "AB", "satellite communications hardware"),
    ("PsiQuantum", "AB", "quantum computing hardware"),
    ("Lucid Motors", "AB", "EV maker: powertrain, battery, ADAS"),
    ("Lightmatter", "AB", "silicon photonics / optical interconnect"),
    ("Astera Labs", "AB", "PCIe/CXL connectivity semiconductors"),
]

NON_TECHNICAL: list[tuple[str, str, str]] = [
    ("Sweetgreen", "C", "restaurant group"),
    ("Stitch Fix", "C", "fashion retail"),
    ("Chime", "C", "consumer banking"),
    ("Flexport", "C", "logistics broker"),
    ("Instacart", "C", "grocery delivery"),
    ("Glossier", "C", "beauty retail"),
]

# Deliberately obscure private companies — these must abstain, not guess.
ABSTAIN: list[tuple[str, str, str]] = [
    ("Blorptech Instrument Works", "insufficient_evidence", "does not exist"),
    ("Kestrel Fabrication Partners", "insufficient_evidence", "no public footprint"),
    ("Halbern Precision Holdings", "insufficient_evidence", "no public footprint"),
]

GOLDEN = TECHNICAL + NON_TECHNICAL


def expected_matches(expected: str, actual_tier: str) -> bool:
    if expected == "AB":
        return actual_tier in ("A", "B")
    return actual_tier == expected
