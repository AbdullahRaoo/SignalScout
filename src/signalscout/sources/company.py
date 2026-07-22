"""Company facts from Wikipedia article pages (headcount, industry, HQ).

Wikipedia's robots.txt disallows /w/api.php and /api/ for generic agents, so we
do NOT use the search or REST APIs. Ordinary article pages under /wiki/ are
allowed (only /wiki/Special: is blocked), so we fetch those directly and parse
the infobox. Without an API we guess likely article titles and accept the first
page that actually looks like a company infobox.
"""

from __future__ import annotations

import html
import re

from ..pipeline.scoring import CompanyFacts
from .http import PoliteClient

WIKI = "https://en.wikipedia.org/wiki/{title}"
_TAG_RE = re.compile(r"<[^>]+>")


def _title_candidates(name: str) -> list[str]:
    base = name.strip().replace(" ", "_")
    cap = base[:1].upper() + base[1:]
    return [
        cap,
        f"{cap}_Industries",
        f"{cap}_Technologies",
        f"{cap}_Inc.",
        f"{cap}_(company)",
    ]


def _field(page: str, label: str, window: int = 300) -> str:
    m = re.search(re.escape(label) + r"(.{0," + str(window) + r"})", page, re.S)
    if not m:
        return ""
    seg = _TAG_RE.sub(" ", m.group(1))
    return html.unescape(re.sub(r"\s+", " ", seg)).strip()


def _parse_headcount(raw: str) -> int | None:
    m = re.search(r"([\d,]{2,})", raw)
    if not m:
        return None
    try:
        return int(m.group(1).replace(",", ""))
    except ValueError:
        return None


def collect_company_facts(client: PoliteClient, name: str) -> tuple[CompanyFacts, list[str]]:
    """Return (facts, notes). Missing data yields empty facts, never an exception."""
    for title in _title_candidates(name):
        url = WIKI.format(title=title)
        res = client.get(url)
        if not res.ok or "Number of employees" not in res.text:
            continue

        headcount = _parse_headcount(_field(res.text, "Number of employees", 120))
        if headcount is None:
            continue
        industry = _field(res.text, "Industry", 120)
        facts = CompanyFacts(
            headcount=headcount,
            headcount_source_url=url,
            industry=industry.split("Founded")[0].strip()[:80],
        )
        return facts, [f"scale: {headcount:,} employees via {title} (Wikipedia)"]

    return CompanyFacts(), [f"scale: no Wikipedia company infobox found for {name!r}"]
