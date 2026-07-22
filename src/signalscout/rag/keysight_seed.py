"""Seed domain vocabulary: observed signal -> Keysight solution area.

This is the deterministic backbone of the system. It does three jobs:
  1. seeds the signal -> product-line mapping (the RAG index refines it),
  2. supplies the keyword vocabulary for the pre-filter (§12) that decides
     which fetched documents are worth an LLM call,
  3. supplies the buying-intent terms used by deterministic scoring.

Nothing here is proprietary — these are public product-category terms.
"""

from __future__ import annotations

import re

# Solution area -> indicative public technology terms.
PRODUCT_LINES: dict[str, list[str]] = {
    "High-speed digital & optical test": [
        "silicon photonics", "800g", "1.6t", "co-packaged optics", "optical transceiver",
        "coherent optics", "electro-optic", "photonic integrated circuit",
    ],
    "Digital & protocol test": [
        "pcie 6.0", "pcie 7.0", "pcie", "ddr5", "ddr6", "ucie", "serdes",
        "protocol analyzer", "signal integrity", "compliance test", "usb4", "chiplet",
    ],
    "Wireless test": [
        "5g nr", "5g", "6g", "mmwave", "millimeter wave", "rf front-end", "ota chamber",
        "over-the-air", "beamforming", "massive mimo", "spectrum analyzer", "base station",
    ],
    "Automotive & energy": [
        "battery management system", "bms", "ev powertrain", "adas", "radar sensor",
        "charging interoperability", "ccs", "onboard charger", "traction inverter",
        "battery test", "electric vehicle",
    ],
    "Aerospace & defense": [
        "radar", "electronic warfare", "satcom", "spectrum monitoring", "signals intelligence",
        "phased array", "avionics", "military communications", "gnss",
    ],
    "Quantum": [
        "quantum control electronics", "cryo-cmos", "qubit readout", "qubit",
        "quantum computing", "superconducting qubit", "cryogenic",
    ],
    "Semiconductor test": [
        "parametric test", "wafer-level reliability", "tape-out", "tapeout", "new fab",
        "foundry", "wafer probe", "device characterization", "semiconductor fabrication",
        "yield analysis",
    ],
}

# A posting for one of these roles is a strong buying-intent signal in ANY vertical.
BUYING_INTENT_ROLES: list[str] = [
    "test engineer", "validation engineer", "characterization engineer",
    "characterisation engineer", "compliance engineer", "hardware test",
    "rf engineer", "signal integrity engineer", "verification engineer",
    "reliability engineer", "lab manager", "test automation",
]

# Capital-expansion language implying capacity to buy capital equipment.
BUYING_INTENT_EVENTS: list[str] = [
    "new fab", "new facility", "test facility", "standing up a lab", "new lab",
    "tape-out", "tapeout", "certification", "production line", "manufacturing expansion",
    "pilot line", "qualification",
]

_ALL_TERMS = {t for terms in PRODUCT_LINES.values() for t in terms}


def _hits(text: str, terms: list[str] | set[str]) -> list[str]:
    """Whole-word-ish matches, case-insensitive. Returns the matched terms."""
    low = text.lower()
    found = []
    for t in terms:
        # \b works for alphanumeric-bounded terms; terms with . or - are matched literally.
        pattern = r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])"
        if re.search(pattern, low):
            found.append(t)
    return found


def match_product_lines(text: str) -> list[tuple[str, list[str]]]:
    """Return [(solution_area, matched_terms)] for every area with a hit."""
    out = []
    for line, terms in PRODUCT_LINES.items():
        hits = _hits(text, terms)
        if hits:
            out.append((line, hits))
    return out


def buying_intent_hits(text: str) -> list[str]:
    return _hits(text, BUYING_INTENT_ROLES) + _hits(text, BUYING_INTENT_EVENTS)


def relevance_score(text: str) -> tuple[float, list[str]]:
    """Deterministic pre-filter score for one document (§12 mitigation 1).

    Product-technology hits are worth more than generic intent terms, and we
    return the matched terms so the UI can show *why* a document was kept.
    """
    tech = _hits(text, _ALL_TERMS)
    intent = buying_intent_hits(text)
    score = 2.0 * len(set(tech)) + 1.0 * len(set(intent))
    return score, sorted(set(tech + intent))
