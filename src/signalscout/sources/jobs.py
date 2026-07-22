"""Public job-board collectors: Greenhouse, Lever, Ashby — all keyless.

Given a company slug, each function returns a list of RawDoc (source_type
"hiring"). Failures degrade to an empty list plus a note; they never raise.
"""

from __future__ import annotations

from .http import PoliteClient, now_iso
from .textutil import epoch_ms_to_iso, strip_html
from .types import RawDoc

GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
LEVER = "https://api.lever.co/v0/postings/{slug}?mode=json"
ASHBY = "https://api.ashbyhq.com/posting-api/job-board/{slug}"


def collect_greenhouse(client: PoliteClient, slug: str, limit: int = 60) -> list[RawDoc]:
    res = client.get(GREENHOUSE.format(slug=slug), as_json=True)
    if not res.ok or not isinstance(res.json, dict):
        return []
    docs = []
    for j in res.json.get("jobs", [])[:limit]:
        docs.append(RawDoc(
            source_type="hiring",
            title=j.get("title", ""),
            url=j.get("absolute_url", ""),
            text=strip_html(j.get("content", ""))[:4000],
            published=j.get("updated_at"),
            origin="greenhouse",
            fetched_at=now_iso(),
            from_cache=res.from_cache,
            extra={"location": (j.get("location") or {}).get("name", "")},
        ))
    return docs


def collect_lever(client: PoliteClient, slug: str, limit: int = 60) -> list[RawDoc]:
    res = client.get(LEVER.format(slug=slug), as_json=True)
    if not res.ok or not isinstance(res.json, list):
        return []
    docs = []
    for j in res.json[:limit]:
        docs.append(RawDoc(
            source_type="hiring",
            title=j.get("text", ""),
            url=j.get("hostedUrl", ""),
            text=(j.get("descriptionPlain") or strip_html(j.get("description", "")))[:4000],
            published=epoch_ms_to_iso(j.get("createdAt")),
            origin="lever",
            fetched_at=now_iso(),
            from_cache=res.from_cache,
            extra={"location": (j.get("categories") or {}).get("location", "")},
        ))
    return docs


def collect_ashby(client: PoliteClient, slug: str, limit: int = 60) -> list[RawDoc]:
    res = client.get(ASHBY.format(slug=slug), as_json=True)
    if not res.ok or not isinstance(res.json, dict):
        return []
    docs = []
    for j in res.json.get("jobs", [])[:limit]:
        body = j.get("descriptionPlain") or strip_html(j.get("descriptionHtml", ""))
        if not body:
            body = " ".join(filter(None, [j.get("department", ""), j.get("location", "")]))
        docs.append(RawDoc(
            source_type="hiring",
            title=j.get("title", ""),
            url=j.get("jobUrl", ""),
            text=body[:4000],
            published=j.get("publishedAt") or j.get("publishedDate"),
            origin="ashby",
            fetched_at=now_iso(),
            from_cache=res.from_cache,
            extra={"location": j.get("location", "")},
        ))
    return docs


def collect_jobs(client: PoliteClient, slugs: list[str]) -> tuple[list[RawDoc], list[str]]:
    """Try each board type across slug candidates; return (docs, notes)."""
    notes: list[str] = []
    for slug in slugs:
        for name, fn in (("greenhouse", collect_greenhouse),
                         ("lever", collect_lever),
                         ("ashby", collect_ashby)):
            docs = fn(client, slug)
            if docs:
                notes.append(f"jobs: {len(docs)} postings via {name}/{slug}")
                return docs, notes
    notes.append(f"jobs: no public board found for slugs {slugs}")
    return [], notes
