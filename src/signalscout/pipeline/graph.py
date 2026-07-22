"""The SignalScout LangGraph pipeline.

    resolve_company
      -> gather_signals      (jobs / news / filings / company facts)
      -> prefilter           (deterministic, no LLM)
      -> extract_signals     (LLM, extraction tier -> local first)
      -> check_grounding     (drop claims whose source_url does not resolve)
      -> map_to_product_lines(LLM, judgment tier, RAG-grounded)
      -> score_fit           (deterministic Python)
      -> draft_action        (LLM, judgment tier)

Grounding runs BEFORE mapping and scoring - the spec's diagram places it after,
but a score computed from a claim that is then dropped would be stale, so
unresolvable citations are removed before anything can earn points.

Run:  python -m signalscout.pipeline.graph --company anduril.com
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..llm import LLM
from ..models import Brief, RunStats
from ..sources.company import collect_company_facts
from ..sources.filings import collect_filings
from ..sources.http import PoliteClient
from ..sources.jobs import collect_jobs
from ..sources.news import collect_news
from ..sources.resolve import resolve_company
from .action import draft_action
from .extract import extract_signals
from .grounding import check_grounding
from .mapping import map_to_product_lines
from .prefilter import prefilter
from .scoring import CompanyFacts, score_fit


def _extend(a: list, b: list) -> list:
    return (a or []) + (b or [])


class State(TypedDict, total=False):
    raw_input: str
    company_name: str
    domain: str
    slugs: list[str]
    raw_docs: list[Any]
    filter_decisions: list[Any]
    kept_docs: list[Any]
    screened_docs: int
    signals: list[Any]
    matches: list[Any]
    facts: Any
    fit: Any
    support: dict
    action: Any
    notes: Annotated[list[str], _extend]
    abstentions: Annotated[list[str], _extend]
    llm: Any
    client: Any


# ---- nodes ----------------------------------------------------------------

def n_resolve(state: State) -> State:
    ref = resolve_company(state["raw_input"])
    return {"company_name": ref.name, "domain": ref.domain, "slugs": ref.slugs,
            "notes": [f"resolved to name={ref.name!r} domain={ref.domain!r}"]}


def n_gather(state: State) -> State:
    client: PoliteClient = state["client"]
    name = state["company_name"]

    jobs, jn = collect_jobs(client, state["slugs"])
    news, nn = collect_news(client, name, limit=12)
    filings, fn = collect_filings(client, name)
    facts, cn = collect_company_facts(client, name)

    docs = jobs + news + filings
    notes = jn + nn + fn + cn
    abst = []
    if not docs:
        abst.append("no public documents found from job boards, news or SEC filings")
    return {"raw_docs": docs, "facts": facts, "notes": notes, "abstentions": abst}


def n_prefilter(state: State) -> State:
    kept, decisions = prefilter(state.get("raw_docs") or [])
    skipped = len(decisions) - len(kept)
    return {"kept_docs": kept, "filter_decisions": decisions,
            "notes": [f"prefilter: kept {len(kept)} of {len(decisions)} documents "
                      f"({skipped} skipped without an LLM call)"]}


def n_extract(state: State) -> State:
    signals, notes, screened = extract_signals(state["llm"], state.get("kept_docs") or [])
    return {"signals": signals, "notes": notes, "screened_docs": screened}


def n_ground(state: State) -> State:
    kept, abst = check_grounding(state["client"], state.get("signals") or [])
    return {"signals": kept, "abstentions": abst,
            "notes": [f"grounding: {len(kept)} claims have resolvable sources"]}


def n_map(state: State) -> State:
    matches, notes = map_to_product_lines(state["llm"], state.get("signals") or [])
    return {"matches": matches, "notes": notes}


def n_score(state: State) -> State:
    # Score buying intent against the documents we actually fetched, not the
    # model's paraphrase of them.
    evidence_text = {
        d.url: f"{d.title} {d.text}"
        for d in (state.get("kept_docs") or []) if d.url
    }
    result = score_fit(state.get("signals") or [],
                       state.get("matches") or [],
                       state.get("facts") or CompanyFacts(),
                       screened_docs=state.get("screened_docs", 0),
                       evidence_text=evidence_text)
    return {"fit": result.fit, "support": result.support,
            "abstentions": result.abstentions,
            "notes": [f"score: total={result.fit.total} tier={result.fit.tier}"]}


def n_action(state: State) -> State:
    action, notes = draft_action(state["llm"], state["company_name"],
                                 state.get("signals") or [],
                                 state.get("matches") or [],
                                 state["fit"])
    return {"action": action, "notes": notes}


def build_graph():
    g = StateGraph(State)
    g.add_node("resolve_company", n_resolve)
    g.add_node("gather_signals", n_gather)
    g.add_node("prefilter", n_prefilter)
    g.add_node("extract_signals", n_extract)
    g.add_node("check_grounding", n_ground)
    g.add_node("map_to_product_lines", n_map)
    g.add_node("score_fit", n_score)
    g.add_node("draft_action", n_action)

    g.add_edge(START, "resolve_company")
    g.add_edge("resolve_company", "gather_signals")
    g.add_edge("gather_signals", "prefilter")
    g.add_edge("prefilter", "extract_signals")
    g.add_edge("extract_signals", "check_grounding")
    g.add_edge("check_grounding", "map_to_product_lines")
    g.add_edge("map_to_product_lines", "score_fit")
    g.add_edge("score_fit", "draft_action")
    g.add_edge("draft_action", END)
    return g.compile()


# ---- public API -----------------------------------------------------------

def run_brief(raw_input: str, llm: LLM | None = None,
              client: PoliteClient | None = None) -> tuple[Brief, dict]:
    """Run the pipeline and return (brief, debug_state)."""
    llm = llm or LLM()
    client = client or PoliteClient()
    started = time.perf_counter()

    final = build_graph().invoke({
        "raw_input": raw_input, "llm": llm, "client": client,
        "notes": [], "abstentions": [],
    })

    stats = _collect_stats(final, started)
    brief = Brief(
        company=final.get("company_name", raw_input),
        resolved_domain=final.get("domain", ""),
        run_id=str(uuid.uuid4()),
        generated_at=datetime.now(timezone.utc).isoformat(),
        signals=final.get("signals") or [],
        product_line_matches=final.get("matches") or [],
        fit_score=final["fit"],
        recommended_action=final.get("action"),
        abstentions=final.get("abstentions") or [],
        run_stats=stats,
    )
    return brief, final


def _collect_stats(final: dict, started: float) -> RunStats:
    """Read the JSONL log this run produced to build honest run stats."""
    from ..llm.run_log import LOGS_DIR
    import json

    local = remote = tin = tout = 0
    providers: list[str] = []
    tok_s: list[float] = []

    path = LOGS_DIR / f"llm-{datetime.now(timezone.utc):%Y%m%d}.jsonl"
    if path.exists():
        cutoff = time.time() - (time.perf_counter() - started) - 1
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if rec.get("event") != "ok":
                continue
            ts = datetime.fromisoformat(rec["ts"]).timestamp()
            if ts < cutoff:
                continue
            tin += rec.get("tokens_in", 0)
            tout += rec.get("tokens_out", 0)
            providers.append(rec.get("provider", ""))
            if rec.get("served_local"):
                local += 1
                if rec.get("local_tok_s"):
                    tok_s.append(float(rec["local_tok_s"]))
            else:
                remote += 1

    docs = final.get("raw_docs") or []
    cache_hits = sum(1 for d in docs if getattr(d, "from_cache", False))
    return RunStats(
        latency_ms=int((time.perf_counter() - started) * 1000),
        tokens_in=tin, tokens_out=tout,
        provider_used=",".join(sorted(set(p for p in providers if p))),
        cache_hits=cache_hits,
        local_calls=local, remote_calls=remote,
        local_tok_s=(sum(tok_s) / len(tok_s)) if tok_s else None,
        cache_hit=bool(docs) and cache_hits == len(docs),
    )


if __name__ == "__main__":
    import argparse
    import sys

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    ap = argparse.ArgumentParser()
    ap.add_argument("--company", required=True)
    args = ap.parse_args()

    brief, _ = run_brief(args.company)
    print(brief.model_dump_json(indent=2))
