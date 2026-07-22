"""M1 demo: show raw signals collected for two real companies.

Run:  python scripts/collect_demo.py anduril.com sweetgreen
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

from signalscout.sources.http import PoliteClient  # noqa: E402
from signalscout.sources.jobs import collect_jobs  # noqa: E402
from signalscout.sources.news import collect_news  # noqa: E402
from signalscout.sources.resolve import resolve_company  # noqa: E402


def run(client: PoliteClient, raw: str) -> None:
    ref = resolve_company(raw)
    print(f"\n{'='*70}\n{raw}  ->  name={ref.name!r} domain={ref.domain!r} slugs={ref.slugs}\n{'='*70}")

    jobs, jnotes = collect_jobs(client, ref.slugs)
    news, nnotes = collect_news(client, ref.name or ref.slugs[0], limit=8)
    for n in jnotes + nnotes:
        print(f"  [{n}]")

    print(f"\n  HIRING signals ({len(jobs)}) — showing up to 5:")
    for d in jobs[:5]:
        cache = "cache" if d.from_cache else "live"
        print(f"    - [{cache}] {d.title[:60]:60s} | {d.published or '?':25s}")
        print(f"        {d.url}")

    print(f"\n  NEWS signals ({len(news)}) — showing up to 5:")
    for d in news[:5]:
        cache = "cache" if d.from_cache else "live"
        print(f"    - [{cache}] {d.title[:70]}")
        print(f"        {d.published or '?'}  {d.url[:90]}")


def main() -> None:
    companies = sys.argv[1:] or ["anduril.com", "sweetgreen"]
    client = PoliteClient()
    for c in companies:
        run(client, c)
    print("\nAll fetches obeyed robots.txt, rate-limited to <=1 req/s/domain, cached 24h.\n")


if __name__ == "__main__":
    main()
