"""Resolve a raw user input into a company reference.

Best-effort and offline: turns "anduril.com" or "Anduril Industries" into a
name, a domain (when given), and slug candidates to try against public job
boards. The pipeline tries each slug and keeps whatever returns data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse


@dataclass
class CompanyRef:
    raw: str
    name: str
    domain: str = ""
    slugs: list[str] = field(default_factory=list)


# Job-board tokens often append a corporate suffix to the brand name.
_SUFFIXES = ("industries", "inc", "technologies", "tech", "labs", "hq", "co")


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _candidates(label: str, name: str = "") -> list[str]:
    base = _slugify(label)
    cands = [base] + [base + suf for suf in _SUFFIXES]
    if name:
        cands.append(_slugify(name))
        cands.append(re.sub(r"\s+", "-", name.strip().lower()))
    return _dedup(cands)


def resolve_company(raw: str) -> CompanyRef:
    raw = raw.strip()
    candidate = raw
    if "://" in candidate:
        candidate = urlparse(candidate).netloc or candidate

    if "." in candidate and " " not in candidate:
        domain = candidate.lower().lstrip("www.")
        label = domain.split(".")[0]
        name = label.capitalize()
        return CompanyRef(raw=raw, name=name, domain=domain, slugs=_candidates(label))

    return CompanyRef(raw=raw, name=raw, domain="", slugs=_candidates(raw, raw))


def _dedup(items: list[str]) -> list[str]:
    seen, out = set(), []
    for it in items:
        if it and it not in seen:
            seen.add(it)
            out.append(it)
    return out
