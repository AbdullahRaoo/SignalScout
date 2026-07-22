"""Write the latest eval results into the README between the EVAL markers.

Run:  python scripts/update_readme_eval.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

from signalscout.storage import db  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
START = "<!-- EVAL_TABLE_START -->"
END = "<!-- EVAL_TABLE_END -->"

LABELS = {
    "tier_accuracy": "Tier accuracy (vs hand labels)",
    "citation_validity": "**Citation validity** (resolves AND still supports the claim)",
    "groundedness_supported": "Groundedness: fully supported (judge = Groq, generator = Gemini)",
    "abstention_correctness": "Abstention correctness (obscure companies)",
    "latency_p50_s": "Latency p50",
    "latency_p95_s": "Latency p95",
    "avg_tokens_per_run": "Avg tokens per run",
    "degraded_runs": "Runs degraded by provider rate limits",
}
UNITS = {"latency_p50_s": "s", "latency_p95_s": "s"}


def build_block(ev: dict) -> str:
    s = ev["results"]["summary"]
    rows = ev["results"].get("rows", [])

    out = [f"Run {ev['ran_at']} UTC · generator `{ev['model']}` · judge `llama-3.3-70b-versatile` (Groq)\n"]

    if s.get("valid") is False:
        degraded = s.get("degraded_runs", "?")
        out += [
            f"> **⚠ This run is not a valid measurement of agent quality.** "
            f"{degraded} runs had an LLM call fail outright after the free-tier "
            f"quota was exhausted mid-eval (Gemini hit its daily cap, then Groq's "
            f"12k tokens/minute bucket). **Tier accuracy and groundedness below "
            f"measure provider quota, not judgement** — a company whose extraction "
            f"call never returned looks identical to one with no evidence.\n>\n"
            f"> **Citation validity and abstention correctness remain meaningful**, "
            f"since they are computed from the runs that did complete.\n>\n"
            f"> Re-run `python eval/run_eval.py` on fresh quota for publishable "
            f"tier numbers.\n",
        ]

    out += ["| Metric | Result |", "|---|---|"]
    for key, label in LABELS.items():
        if key in s:
            out.append(f"| {label} | {s[key]}{UNITS.get(key, '')} |")

    if rows:
        out += ["", "<details><summary>Per-company results</summary>", "",
                "| Company | Expected | Got | Score | Signals | Citations valid | Latency | Result |",
                "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            out.append(
                f"| {r['company']} | {r['expected']} | {r['tier']} "
                f"| {r.get('score', '-')} | {r.get('signals', '-')} "
                f"| {r.get('citations', '-')} | {r.get('latency_s', 0)}s "
                f"| {'pass' if r.get('ok') else 'FAIL'} |"
            )
        out += ["", "</details>"]
    return "\n".join(out)


def main() -> None:
    ev = db.latest_eval()
    if not ev:
        print("No eval results in the database. Run: python eval/run_eval.py")
        raise SystemExit(1)

    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    if START not in text or END not in text:
        print("README markers not found.")
        raise SystemExit(1)

    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    readme.write_text(f"{head}{START}\n{build_block(ev)}\n{END}{tail}", encoding="utf-8")
    print(f"README updated with eval from {ev['ran_at']}")


if __name__ == "__main__":
    main()
