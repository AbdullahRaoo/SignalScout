"""SignalScout evaluation harness.

Run:  python eval/run_eval.py            (full golden set + abstention set)
      python eval/run_eval.py --limit 3  (quick smoke run)

Reports:
  1. Tier accuracy vs hand labels
  2. Citation validity  - % of source_urls that return 200 AND whose page still
     contains the supporting text  (the headline number)
  3. Groundedness      - LLM-as-judge on a DIFFERENT provider than the generator
  4. Abstention correctness on deliberately obscure companies
  5. Latency p50/p95 and tokens per run
"""

from __future__ import annotations

import argparse
import pathlib
import statistics
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

from pydantic import BaseModel, Field  # noqa: E402

from golden_set import ABSTAIN, GOLDEN, expected_matches  # noqa: E402
from signalscout.config import settings  # noqa: E402
from signalscout.llm import LLM, LLMError  # noqa: E402
from signalscout.models import Brief  # noqa: E402
from signalscout.pipeline.grounding import contains_supporting_text  # noqa: E402
from signalscout.pipeline.graph import run_brief  # noqa: E402
from signalscout.sources.http import PoliteClient  # noqa: E402
from signalscout.storage import db  # noqa: E402


# ---- metric 2: citation validity -----------------------------------------

def citation_validity(client: PoliteClient, brief: Brief) -> tuple[int, int]:
    """(valid, total) — a citation is valid if it resolves AND still supports the claim."""
    valid = 0
    for s in brief.signals:
        res = client.get(s.source_url)
        if res.ok and contains_supporting_text(res.text or "", s.summary):
            valid += 1
    return valid, len(brief.signals)


# ---- metric 3: groundedness (judge on a different provider) ---------------

class _Verdict(BaseModel):
    signal_id: int
    rating: str = Field(..., description="supported | partially | unsupported")


class _Judgement(BaseModel):
    verdicts: list[_Verdict] = Field(default_factory=list)


JUDGE_SYSTEM = (
    "You are grading whether each claim is supported by the excerpt from the page "
    "it cites. Rate each claim 'supported', 'partially', or 'unsupported'. "
    "Judge only against the excerpt provided. Return JSON only."
)


def groundedness(judge: LLM, client: PoliteClient, brief: Brief) -> dict[str, int]:
    counts = {"supported": 0, "partially": 0, "unsupported": 0}
    if not brief.signals:
        return counts

    blocks = []
    for s in brief.signals[:10]:
        res = client.get(s.source_url)
        excerpt = " ".join((res.text or "")[:4000].split())[:900]
        blocks.append(f"[{s.id}] CLAIM: {s.summary}\nPAGE EXCERPT: {excerpt}")

    try:
        out = judge.complete(
            [{"role": "system", "content": JUDGE_SYSTEM},
             {"role": "user", "content": "\n\n".join(blocks)}],
            schema=_Judgement, tier="judgment")
    except LLMError:
        return counts

    for v in (out.data.verdicts if out.data else []):
        r = v.rating.strip().lower()
        if r in counts:
            counts[r] += 1
    return counts


# ---- main -----------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="only run the first N of each set")
    args = ap.parse_args()

    golden = GOLDEN[:args.limit] if args.limit else GOLDEN
    abstain = ABSTAIN[:args.limit] if args.limit else ABSTAIN

    client = PoliteClient()
    generator = LLM()
    # The judge MUST be a different provider than the generator (§7).
    judge = LLM(disabled={"gemini", "ollama"})

    rows: list[dict] = []
    latencies: list[int] = []
    tokens: list[int] = []
    cite_valid = cite_total = 0
    ground_totals = {"supported": 0, "partially": 0, "unsupported": 0}
    tier_correct = 0

    print(f"\nRunning eval: {len(golden)} labelled + {len(abstain)} abstention cases\n")

    degraded_runs: list[str] = []

    for name, expected, why in golden:
        t0 = time.perf_counter()
        try:
            brief, final = run_brief(name, llm=generator, client=client)
        except Exception as e:  # a broken run is a failed row, not a crashed harness
            rows.append({"company": name, "expected": expected, "tier": f"ERROR: {type(e).__name__}",
                         "ok": False, "signals": 0, "citations": "0/0", "latency_s": 0,
                         "degraded": True})
            degraded_runs.append(name)
            continue

        # An LLM call that never completed means this row measures our provider
        # quota, not the agent's judgement. Track it so the summary can say so
        # instead of quietly reporting a bad score as a real result.
        notes = final.get("notes", [])
        is_degraded = any("failed" in n for n in notes)
        if is_degraded:
            degraded_runs.append(name)

        v, t = citation_validity(client, brief)
        cite_valid += v
        cite_total += t
        g = groundedness(judge, client, brief)
        for k in ground_totals:
            ground_totals[k] += g[k]

        ok = expected_matches(expected, brief.fit_score.tier)
        tier_correct += ok
        latencies.append(brief.run_stats.latency_ms)
        tokens.append(brief.run_stats.tokens_in + brief.run_stats.tokens_out)
        db.save_run(brief)

        rows.append({
            "company": name, "expected": expected, "tier": brief.fit_score.tier,
            "score": brief.fit_score.total, "ok": ok, "signals": len(brief.signals),
            "citations": f"{v}/{t}", "latency_s": round(brief.run_stats.latency_ms / 1000, 1),
            "degraded": is_degraded,
        })
        print(f"  {'PASS' if ok else 'FAIL'}{'  [DEGRADED]' if is_degraded else ''}  "
              f"{name:22s} expected={expected:3s} "
              f"got={brief.fit_score.tier:22s} score={brief.fit_score.total:3d} "
              f"cites={v}/{t}  {time.perf_counter()-t0:.0f}s")

    # abstention set
    abstain_correct = 0
    for name, expected, why in abstain:
        try:
            brief, _ = run_brief(name, llm=generator, client=client)
            got = brief.fit_score.tier
        except Exception as e:
            got = f"ERROR: {type(e).__name__}"
        ok = got == "insufficient_evidence"
        abstain_correct += ok
        latencies.append(0)
        rows.append({"company": name, "expected": "abstain", "tier": got, "ok": ok,
                     "signals": 0, "citations": "-", "latency_s": 0})
        print(f"  {'PASS' if ok else 'FAIL'}  {name:22s} expected=abstain got={got}")

    # ---- summary ----
    cite_pct = (100.0 * cite_valid / cite_total) if cite_total else 0.0
    g_total = sum(ground_totals.values())
    g_pct = (100.0 * ground_totals["supported"] / g_total) if g_total else 0.0
    real_lat = [l for l in latencies if l]

    n_degraded = len(degraded_runs)
    valid = n_degraded == 0 and g_total > 0

    summary = {
        "tier_accuracy": f"{tier_correct}/{len(golden)}",
        "citation_validity": f"{cite_pct:.0f}%",
        "groundedness_supported": f"{g_pct:.0f}%" if g_total else "n/a (judge unavailable)",
        "abstention_correctness": f"{abstain_correct}/{len(abstain)}",
        "latency_p50_s": round(statistics.median(real_lat) / 1000, 1) if real_lat else 0,
        "latency_p95_s": round(sorted(real_lat)[int(len(real_lat) * 0.95) - 1] / 1000, 1) if real_lat else 0,
        "avg_tokens_per_run": int(statistics.mean(tokens)) if tokens else 0,
        "degraded_runs": f"{n_degraded}/{len(golden)}",
        "valid": valid,
    }

    print("\n" + "=" * 66)
    print(f"{'metric':28s} value")
    print("-" * 66)
    for k, v in summary.items():
        print(f"{k:28s} {v}")
    print("=" * 66)
    print(f"generator: {settings.gemini_model} (gemini) | judge: {settings.groq_model} (groq)")
    print(f"citations checked: {cite_valid}/{cite_total} valid")

    if not valid:
        print("\n" + "!" * 66)
        print("THIS RUN IS NOT A VALID MEASUREMENT OF AGENT QUALITY.")
        if n_degraded:
            print(f"{n_degraded} run(s) had an LLM call fail outright "
                  f"({', '.join(degraded_runs[:6])}{'...' if n_degraded > 6 else ''}).")
        if not g_total:
            print("The groundedness judge returned nothing - it was rate-limited too.")
        print("Tier accuracy and groundedness measure provider quota here, not judgement.")
        print("Citation validity and abstention correctness are still meaningful:")
        print("they depend on runs that did complete.")
        print("Re-run once quota resets to get publishable numbers.")
        print("!" * 66)

    payload = {"summary": summary, "rows": rows}
    db.save_eval(payload, model=settings.gemini_model)

    # Also write a committed artifact. SQLite is gitignored, so without this the
    # deployed app has no eval numbers to show — and the eval table is one of
    # the main things a reviewer looks for.
    import json
    from datetime import datetime, timezone

    results_path = pathlib.Path(__file__).resolve().parents[1] / "data" / "eval_results.json"
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(json.dumps({
        "ran_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "model": settings.gemini_model,
        "judge": settings.groq_model,
        "results": payload,
    }, indent=2), encoding="utf-8")

    print(f"\nSaved to SQLite and to {results_path.relative_to(results_path.parents[1])}")
    print("(commit that file so the deployed app can show these numbers).")


if __name__ == "__main__":
    main()
