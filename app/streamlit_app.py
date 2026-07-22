"""SignalScout UI — Scout / Evidence / Runs / Eval.

Run:  streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json
import pathlib
import sys

import streamlit as st

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from signalscout.config import settings  # noqa: E402
from signalscout.models import Brief  # noqa: E402
from signalscout.rag.solution_corpus import DISCLAIMER  # noqa: E402
from signalscout.storage import db  # noqa: E402

st.set_page_config(page_title="SignalScout", page_icon="ok", layout="wide")

TIER_STYLE = {
    "A": ("#0b6b3a", "Tier A - strong fit"),
    "B": ("#8a6d00", "Tier B - worth a look"),
    "C": ("#6b2b2b", "Tier C - poor fit"),
    "insufficient_evidence": ("#4a4a6a", "INSUFFICIENT EVIDENCE - abstained"),
}

EXAMPLES = ["anduril.com", "sweetgreen", "Blorptech Instrument Works"]


# ---------------------------------------------------------------- helpers
def tier_banner(brief: Brief) -> None:
    colour, label = TIER_STYLE.get(brief.fit_score.tier, ("#333", brief.fit_score.tier))
    st.markdown(
        f"<div style='background:{colour};color:#fff;padding:14px 18px;"
        f"border-radius:8px;font-size:1.15rem;font-weight:600'>{label}"
        f" &nbsp;|&nbsp; score {brief.fit_score.total}/100</div>",
        unsafe_allow_html=True,
    )


def render_brief(brief: Brief) -> None:
    tier_banner(brief)

    if brief.abstentions:
        st.warning("**What this brief could not determine**\n\n"
                   + "\n".join(f"- {a}" for a in brief.abstentions))

    b = brief.fit_score.breakdown
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Signal recency", f"{b.signal_recency}/25")
    c2.metric("Product match", f"{b.product_line_match}/30")
    c3.metric("Buying intent", f"{b.buying_intent}/25")
    c4.metric("Company scale", f"{b.company_scale}/20")

    st.subheader(f"Signals ({len(brief.signals)}) - every claim carries a live source")
    if not brief.signals:
        st.info("No source-backed signals were found.")
    for s in brief.signals:
        date = (s.observed_date or "")[:10]
        st.markdown(
            f"**[{s.id}]** `{s.type}` {s.summary}  \n"
            f"<span style='color:#888'>{date} &middot; confidence {s.confidence} &middot; "
            f"<a href='{s.source_url}' target='_blank'>source</a></span>",
            unsafe_allow_html=True,
        )

    if brief.product_line_matches:
        st.subheader("Solution areas")
        for m in brief.product_line_matches:
            st.markdown(f"- **{m.keysight_line}** (strength {m.strength:.1f}) - {m.why}  \n"
                        f"  <span style='color:#888'>evidence: signals {m.evidence_signal_ids}</span>",
                        unsafe_allow_html=True)

    a = brief.recommended_action
    if a and a.next_best_action:
        st.subheader("Recommended action")
        st.markdown(f"**Next best action:** {a.next_best_action}")
        if a.discovery_questions:
            for q in a.discovery_questions:
                st.markdown(f"- {q}")
        if a.draft_outreach:
            st.text_area("Draft outreach", a.draft_outreach, height=170)

    rs = brief.run_stats
    st.caption(
        f"{rs.latency_ms/1000:.1f}s &middot; provider(s): {rs.provider_used or 'n/a'} "
        f"&middot; local calls {rs.local_calls} / remote {rs.remote_calls} "
        f"&middot; {rs.tokens_in}+{rs.tokens_out} tokens "
        f"&middot; {rs.cache_hits} cached fetches"
    )
    st.download_button("Download brief JSON", brief.model_dump_json(indent=2),
                       file_name=f"{brief.company}_brief.json", mime="application/json")


# ---------------------------------------------------------------- tabs
def tab_scout() -> None:
    st.caption(f"Runtime profile: **{settings.runtime_profile}** - "
               f"extraction runs {'locally on Ollama' if settings.runtime_profile == 'laptop' else 'in the cloud'} "
               "with automatic cloud failover.")

    col_a, col_b = st.columns([3, 1])
    company = col_a.text_input("Company name or domain", value=st.session_state.get("company", "anduril.com"))
    use_cache = col_b.checkbox("Use today's cache", value=True)

    st.write("Examples: " + " &middot; ".join(f"`{e}`" for e in EXAMPLES))

    if st.button("Scout this account", type="primary"):
        from signalscout.pipeline.graph import run_brief

        cached = db.cached_brief(company) if use_cache else None
        if cached:
            st.success("Served from today's cache (no new fetches or LLM calls).")
            st.session_state["brief"] = cached.model_dump_json()
            st.session_state["evidence"] = json.dumps(
                (db.get_run(cached.run_id) or {}).get("evidence_json") or "{}")
        else:
            progress = st.progress(0.0, text="Starting...")
            steps = ["resolving company", "gathering public signals", "screening documents",
                     "extracting signals", "checking citations", "mapping solution areas",
                     "scoring", "drafting action"]
            progress.progress(0.1, text=steps[0])
            with st.spinner("Running the pipeline (first run fetches live sources)..."):
                brief, final = run_brief(company)
            progress.progress(1.0, text="done")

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
            st.session_state["brief"] = brief.model_dump_json()
            st.session_state["evidence"] = json.dumps(evidence)

    if "brief" in st.session_state:
        brief = Brief.model_validate_json(st.session_state["brief"])
        render_brief(brief)

        st.divider()
        st.subheader("Human review")
        note = st.text_input("Reviewer note (optional)")
        r1, r2, r3 = st.columns(3)
        for col, label, status in ((r1, "Approve", "approved"),
                                   (r2, "Reject", "rejected"),
                                   (r3, "Mark edited", "edited")):
            if col.button(label):
                db.set_review(brief.run_id, status, note)
                st.success(f"Recorded '{status}' for run {brief.run_id[:8]}")


def tab_evidence() -> None:
    st.subheader("Evidence - what was fetched, and what the pre-filter skipped")
    raw = st.session_state.get("evidence")
    if not raw:
        st.info("Run a scout first.")
        return
    ev = json.loads(raw)
    if isinstance(ev, str):
        ev = json.loads(ev or "{}")

    if ev.get("notes"):
        st.markdown("**Pipeline notes**")
        for n in ev["notes"]:
            st.markdown(f"- {n}")

    rows = ev.get("decisions") or []
    if not rows:
        st.info("No documents were fetched.")
        return
    st.markdown(f"**{len(rows)} documents fetched** - "
                f"{sum(1 for r in rows if r['kept'])} sent to the model, "
                f"{sum(1 for r in rows if not r['kept'])} skipped without an LLM call.")
    st.dataframe(
        [{"kept": r["kept"], "score": round(r["score"], 1), "source": r["origin"],
          "cached": r["from_cache"], "published": (r["published"] or "")[:10],
          "title": r["title"][:70], "why": r["reason"],
          "matched": ", ".join(r["matched_terms"][:5]), "url": r["url"]}
         for r in rows],
        use_container_width=True, hide_index=True,
    )


def tab_runs() -> None:
    st.subheader("Run history")
    runs = db.list_runs()
    if not runs:
        st.info("No runs recorded yet.")
        return
    st.dataframe(
        [{"company": r["company"], "tier": r["tier"], "score": r["total"],
          "latency_s": round((r["latency_ms"] or 0) / 1000, 1),
          "provider": r["provider"], "local": r["local_calls"], "remote": r["remote_calls"],
          "review": r["review_status"], "when": (r["generated_at"] or "")[:19],
          "run_id": r["run_id"][:8]}
         for r in runs],
        use_container_width=True, hide_index=True,
    )


def tab_eval() -> None:
    st.subheader("Latest evaluation run")
    ev = db.latest_eval()
    if not ev:
        st.info("No eval recorded yet. Run `python eval/run_eval.py`.")
        return
    st.caption(f"Ran at {ev['ran_at']} - generator {ev['model'] or 'n/a'}, judge on a different provider")
    res = ev["results"]
    summary = dict(res.get("summary", {}))
    valid = summary.pop("valid", None)
    degraded = summary.get("degraded_runs", "")

    if valid is False:
        st.error(
            f"**This run is not a valid measurement of agent quality.** "
            f"{degraded} runs lost an LLM call to free-tier rate limits. A run whose "
            f"extraction never returned is indistinguishable from one with no evidence, "
            f"so **tier accuracy and groundedness below reflect provider quota, not "
            f"judgement**. Citation validity and abstention correctness are still "
            f"meaningful - they come from the runs that completed."
        )

    headline = {k: summary[k] for k in
                ("citation_validity", "abstention_correctness", "tier_accuracy", "degraded_runs")
                if k in summary}
    cols = st.columns(len(headline) or 1)
    for col, (k, v) in zip(cols, headline.items()):
        col.metric(k.replace("_", " "), v)

    rest = {k: v for k, v in summary.items() if k not in headline}
    if rest:
        st.caption(" · ".join(f"{k.replace('_', ' ')}: {v}" for k, v in rest.items()))

    rows = res.get("rows")
    if rows:
        st.dataframe(
            [{**{k: v for k, v in r.items() if k != "degraded"},
              "note": "rate-limited" if r.get("degraded") else ""} for r in rows],
            use_container_width=True, hide_index=True,
        )


# ---------------------------------------------------------------- main
st.title("SignalScout")
st.caption("Give it a company, get an account brief every claim of which carries a live source URL - "
           "and which abstains when the evidence is not there.")

t1, t2, t3, t4 = st.tabs(["Scout", "Evidence", "Runs", "Eval"])
with t1:
    tab_scout()
with t2:
    tab_evidence()
with t3:
    tab_runs()
with t4:
    tab_eval()

st.divider()
st.caption(f"Public data only. {DISCLAIMER}")
