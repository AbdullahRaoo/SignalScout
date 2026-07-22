"""SEC EDGAR filings (keyless; requires a descriptive User-Agent with contact).

Only helps for public companies — a private company simply yields no filings,
which is recorded as a note rather than treated as an error.
"""

from __future__ import annotations

from .http import PoliteClient, now_iso
from .types import RawDoc

TICKERS = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"
DOC_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"

INTERESTING_FORMS = {"8-K", "10-K", "10-Q", "S-1", "424B4"}


def _find_cik(client: PoliteClient, name: str) -> tuple[str, str] | None:
    res = client.get(TICKERS, as_json=True)
    if not res.ok or not isinstance(res.json, dict):
        return None
    target = name.lower().strip()
    best = None
    for row in res.json.values():
        title = (row.get("title") or "").lower()
        if title == target:
            return str(row["cik_str"]).zfill(10), row.get("title", "")
        if best is None and target and target in title:
            best = (str(row["cik_str"]).zfill(10), row.get("title", ""))
    return best


def collect_filings(client: PoliteClient, name: str, limit: int = 10) -> tuple[list[RawDoc], list[str]]:
    found = _find_cik(client, name)
    if not found:
        return [], [f"filings: no SEC registrant matching {name!r} (likely private)"]
    cik, registrant = found

    res = client.get(SUBMISSIONS.format(cik=cik), as_json=True)
    if not res.ok or not isinstance(res.json, dict):
        return [], [f"filings: EDGAR submissions unavailable ({res.error or res.status})"]

    recent = (res.json.get("filings") or {}).get("recent") or {}
    forms = recent.get("form", [])
    dates = recent.get("filingDate", [])
    accessions = recent.get("accessionNumber", [])
    docs_list = recent.get("primaryDocument", [])

    out: list[RawDoc] = []
    for form, date, acc, doc in zip(forms, dates, accessions, docs_list):
        if form not in INTERESTING_FORMS:
            continue
        out.append(RawDoc(
            source_type="filing",
            title=f"{form} filing by {registrant}",
            url=DOC_URL.format(cik=int(cik), acc=acc.replace("-", ""), doc=doc),
            text=f"{registrant} filed a {form} with the SEC on {date}.",
            published=f"{date}T00:00:00+00:00",
            origin="sec_edgar",
            fetched_at=now_iso(),
            from_cache=res.from_cache,
            extra={"form": form, "cik": cik},
        ))
        if len(out) >= limit:
            break

    return out, [f"filings: {len(out)} recent EDGAR filings for {registrant} (CIK {cik})"]
