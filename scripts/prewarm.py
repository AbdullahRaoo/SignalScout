"""Pre-warm the demo companies so a live walkthrough returns instantly.

Run:  python scripts/prewarm.py

Caching is surfaced in the UI rather than hidden - an honest cache indicator
beats a mysteriously fast demo.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

from signalscout.pipeline.graph import run_brief  # noqa: E402
from signalscout.storage import db  # noqa: E402

DEMO = ["anduril.com", "Sweetgreen", "Blorptech Instrument Works"]


def main() -> None:
    targets = sys.argv[1:] or DEMO
    for name in targets:
        print(f"warming {name} ...", flush=True)
        brief, final = run_brief(name)
        evidence = {
            "notes": final.get("notes", []),
            "decisions": [
                {"title": d.doc.title, "url": d.doc.url, "origin": d.doc.origin,
                 "published": d.doc.published, "from_cache": d.doc.from_cache,
                 "score": d.score, "matched_terms": d.matched_terms,
                 "kept": d.kept, "reason": d.reason}
                for d in (final.get("filter_decisions") or [])
            ],
        }
        db.save_run(brief, evidence)
        db.cache_brief(brief)
        print(f"  -> tier {brief.fit_score.tier} ({brief.fit_score.total}), "
              f"{len(brief.signals)} signals, "
              f"{brief.run_stats.latency_ms/1000:.0f}s, "
              f"{brief.run_stats.remote_calls} cloud calls")
    print("\nDemo companies cached for today.")


if __name__ == "__main__":
    main()
