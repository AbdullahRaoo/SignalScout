"""News collector via the GDELT DOC 2.0 API (keyless, robots-clean).

We deliberately do NOT use Google News RSS: news.google.com/robots.txt is
`Disallow: /` for all agents, and the whole point of this project is that it
obeys robots.txt. GDELT is purpose-built for programmatic access and returns
canonical publisher URLs directly — which is exactly what citation validity
needs (no google.com redirect links to resolve).
"""

from __future__ import annotations

from urllib.parse import quote

from .http import PoliteClient, now_iso
from .textutil import gdelt_to_iso
from .types import RawDoc

GDELT = (
    "https://api.gdeltproject.org/api/v2/doc/doc"
    "?query={q}&mode=ArtList&maxrecords={n}&format=json&sort=DateDesc&timespan={span}"
)


def collect_news(client: PoliteClient, name: str, limit: int = 15,
                 timespan: str = "6months") -> tuple[list[RawDoc], list[str]]:
    url = GDELT.format(q=quote(f'"{name}"'), n=limit, span=timespan)
    res = client.get(url, as_json=True)
    if not res.ok or not isinstance(res.json, dict):
        why = "GDELT rate limit (1 req/5s)" if res.throttled else (res.error or res.status)
        return [], [f"news: unavailable - {why}"]

    docs: list[RawDoc] = []
    seen: set[str] = set()
    for a in res.json.get("articles", []):
        u = a.get("url", "")
        if not u or u in seen:
            continue
        seen.add(u)
        docs.append(RawDoc(
            source_type="news",
            title=a.get("title", ""),
            url=u,
            text=a.get("title", ""),
            published=gdelt_to_iso(a.get("seendate", "")),
            origin="gdelt",
            fetched_at=now_iso(),
            from_cache=res.from_cache,
            extra={"publisher": a.get("domain", "")},
        ))
    return docs, [f"news: {len(docs)} articles for {name!r} via GDELT"]
