# BUILD PROMPT — "SignalScout": a GTM signal-to-action agent

## 1. Your role

You are acting as my senior AI engineering partner. I am a recently-graduated AI engineer in Islamabad with four years of freelance production experience (RAG pipelines, LangGraph agents, FastAPI, Docker). I do not need hand-holding on syntax. I need you to help me build something that survives being read by an engineer who builds GTM agents for a living.

Work in milestones. At the end of each one, run the code, show me real output, and stop for my review before continuing. Do not build the whole thing in one pass.

## 2. Why this exists (read this before writing any code)

I am sending this demo to a person who leads AI/GTM automation at Keysight Technologies — an electronic test & measurement company (oscilloscopes, network analyzers, protocol test, EDA software) selling into 5G/6G, automotive/EV, semiconductor, aerospace & defense, and quantum markets. His mandate is literally "agents for go-to-market."

He will spend about four minutes on this. What will impress him is **not** features. It is:

1. The agent abstains when it doesn't have evidence, instead of confabulating.
2. Every claim carries a live source URL.
3. There is a real evaluation harness with numbers, not vibes.
4. It runs on $0 and the cost/latency is instrumented.

Optimise for those four. Cut anything that competes with them.

## 3. Hard constraint: total cost must be $0

No paid APIs. No credit card anywhere. No paid hosting, no paid database, no paid observability, no trial credits that expire into a bill.

**If any step would require payment, stop and ask me. Never silently substitute a paid service.**

Approved stack — all confirmed free tiers, no credit card required:

| Layer | Choice | Notes |
|---|---|---|
| LLM (primary) | Google AI Studio — Gemini 2.5 Flash | ~1M context, generous-ish RPD |
| LLM (fallback 1) | Groq — Llama 3.3 70B | 30 RPM, very fast |
| LLM (fallback 2) | Cerebras or NVIDIA NIM | for when the others 429 |
| Embeddings | `fastembed` + `BAAI/bge-small-en-v1.5` | local, ONNX, no torch, runs on a weak laptop |
| Vector store | Milvus Lite (`pymilvus`) | embedded, single file, no server |
| Orchestration | LangGraph | |
| UI | Streamlit | |
| Hosting | Streamlit Community Cloud or HF Spaces (free CPU) | public repo |
| Cache | `requests-cache` (SQLite backend) | |
| Storage | SQLite via stdlib `sqlite3` | |
| Tracing | JSONL run logs + a Streamlit "Runs" tab | no external service |
| Screen recording | OBS Studio or Loom free tier | |

Free tiers change monthly and were last verified July 2026. Before Milestone 1, make me confirm each key still works and print the actual observed rate limits into the README.

**Rate limits are the real constraint, not price.** Build the provider layer first (see §6.1) so a 429 on one provider silently fails over to the next. This is not optional polish — the demo will 429 during a live walkthrough if you skip it.

Also: free tiers generally train on your inputs. Only public data goes through this system. Put that line in the README.

## 4. What we are building

**SignalScout** — give it a company, and it returns an account brief a sales engineer could act on today.

**Input:** a company name or domain, e.g. `anduril.com`.

**Output:** a structured brief, rendered in the UI and downloadable as JSON:

```json
{
  "company": "string",
  "resolved_domain": "string",
  "run_id": "uuid",
  "generated_at": "iso8601",
  "signals": [
    {
      "type": "hiring | news | filing | website",
      "summary": "one sentence, my words not the source's",
      "observed_date": "iso8601 | null",
      "source_url": "https://...",
      "confidence": "high | medium | low"
    }
  ],
  "product_line_matches": [
    {
      "keysight_line": "string",
      "why": "which signals imply this",
      "evidence_signal_ids": [0, 3],
      "strength": 0.0
    }
  ],
  "fit_score": {
    "total": 0,
    "tier": "A | B | C | insufficient_evidence",
    "breakdown": {
      "signal_recency": 0,
      "product_line_match": 0,
      "buying_intent": 0,
      "company_scale": 0
    }
  },
  "recommended_action": {
    "next_best_action": "string",
    "discovery_questions": ["q1", "q2", "q3"],
    "draft_outreach": "≤120 words, references a specific cited signal"
  },
  "abstentions": ["what we could not determine and why"],
  "run_stats": { "latency_ms": 0, "tokens_in": 0, "tokens_out": 0, "provider_used": "string", "cache_hits": 0 }
}
```

### Scoring rubric (implement exactly)

- **Signal recency** — 0–25. Signals <30 days old score full; >12 months score 0.
- **Product-line match** — 0–30. Strength of mapping between observed signals and a Keysight solution area.
- **Buying intent** — 0–25. Hiring test/validation/characterisation engineers, standing up a lab, announcing a fab or test facility, tape-out or certification milestones.
- **Company scale** — 0–20. Headcount and capital signals suggesting capacity to buy capital equipment.

Tiers: A ≥ 70, B 45–69, C < 45.

**Non-negotiable rule: any subscore with zero supporting cited URLs is set to 0, and if two or more subscores are unsupported, the whole brief returns `tier: "insufficient_evidence"` and explains what was missing.** Enforce this in code, not in the prompt — an assertion the LLM cannot talk its way past. This behaviour is the single most impressive thing in the demo. Make it visible in the UI.

### Domain knowledge for the signal→product mapping

Seed the mapping with these (the RAG index will refine it):

- "silicon photonics", "800G/1.6T optical", "co-packaged optics" → high-speed digital & optical test
- "PCIe 6.0/7.0", "DDR5/DDR6", "UCIe", "serdes validation" → digital & protocol test
- "5G NR", "6G", "mmWave", "RF front-end", "OTA chamber" → wireless test
- "battery management system", "EV powertrain", "ADAS radar", "charging interoperability" → automotive & energy
- "radar", "electronic warfare", "SATCOM", "spectrum monitoring" → aerospace & defense
- "quantum control electronics", "cryo-CMOS", "qubit readout" → quantum
- "parametric test", "wafer-level reliability", "tape-out", "new fab" → semiconductor
- Any posting for a **test / validation / characterisation / compliance engineer** → strong buying-intent signal regardless of vertical

## 5. Data sources — all free, all keyless

Use official public endpoints. Prefer APIs over scraping.

1. **Greenhouse public job boards** — `https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`
2. **Lever public postings** — `https://api.lever.co/v0/postings/{company}?mode=json`
3. **Ashby public job board** — `https://api.ashbyhq.com/posting-api/job-board/{name}`
4. **SEC EDGAR** — `https://data.sec.gov/submissions/CIK{10-digit}.json` plus full-text search. Requires a descriptive `User-Agent` with a contact email; respect their ~10 req/sec limit.
5. **Google News RSS** — `https://news.google.com/rss/search?q={query}`
6. **Wikipedia / Wikidata REST API** — for headcount, industry, HQ.
7. **The company's own site** — `/careers`, `/news`, `/about`, via `httpx` + `trafilatura`.

Verify each endpoint's current shape at build time; if one has changed or died, degrade gracefully and record it in `abstentions` rather than crashing.

### Scraping rules — treat these as requirements

- Check and obey `robots.txt` before any fetch. Use `urllib.robotparser`.
- Set a real `User-Agent` identifying the project with a contact email.
- Rate-limit to ≤1 request/second per domain. Cache everything for 24h.
- **Never scrape LinkedIn.** It violates their terms and the person receiving this demo would notice immediately.
- Public sources only. No purchased data, no leaked data, no logged-in pages.

## 6. Architecture

### 6.1 Provider abstraction (build this first)

A single `llm.complete(messages, schema=None)` interface behind which sit Gemini → Groq → Cerebras in priority order. On 429 or 5xx: exponential backoff, then fail to the next provider, then return a typed error. Log which provider served each call. Structured output via JSON-schema-constrained prompting with a Pydantic validation pass and one repair retry.

### 6.2 LangGraph flow

```
resolve_company
  ↓
gather_signals  (parallel: jobs / news / filings / website)
  ↓
extract_signals  → normalised Signal objects w/ mandatory source_url
  ↓
retrieve_product_context  → RAG over the Keysight solution index
  ↓
map_to_product_lines
  ↓
score_fit  (deterministic Python, NOT the LLM — the LLM supplies evidence, code does arithmetic)
  ↓
check_grounding  → drop any claim whose source_url doesn't resolve
  ↓
draft_action
  ↓
human_review  (interrupt: approve / reject / edit, persisted to SQLite)
```

Keep arithmetic out of the LLM. Scoring must be reproducible.

### 6.3 RAG index

Build it from **publicly available Keysight solution and product pages only**, crawled politely, chunked ~500 tokens with overlap, embedded locally with fastembed, stored in Milvus Lite. Roughly 150–400 chunks is plenty. Ship the built index in the repo so the demo starts instantly.

Label it in the UI and README as an **unofficial index of public pages, not affiliated with or endorsed by Keysight**. Do not invent internal product data, pricing, or roadmap.

## 7. Evaluation harness — this is not optional

`eval/run_eval.py`, executable with one command, printing a results table.

**Golden set of 12 hand-labelled companies:**
- 6 that should be Tier A/B — e.g. a semiconductor firm, an EV maker, a defence electronics company, a networking hardware vendor, a satellite company, a quantum hardware startup.
- 6 that should be Tier C — a restaurant group, a fashion retailer, a regional bank, a hotel chain, a staffing agency, a logistics broker.

**Metrics to report:**

1. **Tier accuracy** vs. my hand labels.
2. **Citation validity** — % of `source_url`s that return 200 *and* whose page still contains the supporting text. This is the headline number.
3. **Groundedness** — LLM-as-judge, using a *different* provider than the one that generated the brief, scoring each claim as supported / partially / unsupported.
4. **Abstention correctness** — on 3 deliberately obscure private companies, does it correctly return `insufficient_evidence`?
5. **Latency p50/p95** and tokens per run.

Write the results into the README as a table, with the date and the model used. Numbers in a README are what make this read as engineering rather than a toy.

## 8. UI

Streamlit, four tabs:

1. **Scout** — input, live node-by-node progress, rendered brief with every claim as a clickable source link, colour-coded fit tiers.
2. **Evidence** — the raw signals table with fetch timestamps and cache status.
3. **Runs** — history from SQLite: run_id, company, tier, latency, provider, human decision.
4. **Eval** — the last eval run's table.

Make the abstention path visually obvious. Include a preloaded example so it works instantly with no keys.

## 9. Engineering standards

- Python 3.11+, `uv` or plain venv, pinned `requirements.txt`.
- Pydantic models for every boundary. Type hints throughout.
- All config via `.env`; ship `.env.example`; never commit keys.
- `pytest` covering: scoring arithmetic, the zero-citation-zeroes-the-score rule, provider failover, robots.txt compliance, schema validation.
- Structured JSONL logging of every run.
- Graceful degradation everywhere — a dead source produces an abstention, never a stack trace.
- `README.md` with: what it does, a GIF, architecture diagram, eval table, setup in under 5 commands, honest limitations section, and the public-data/unaffiliated disclaimer.
- Conventional commits, one per milestone.

Do not over-engineer. No Docker unless deployment needs it, no microservices, no abstraction layers with one implementation. Small functions, obvious names.

## 10. Build order

- **M0** — repo skeleton, `.env.example`, provider layer with failover, one working LLM call. *Show me the failover working by deliberately exhausting a key.*
- **M1** — signal collectors for jobs + news, with robots.txt + caching. *Show me raw signals for two real companies.*
- **M2** — Keysight public-page crawl, chunk, embed, Milvus Lite index. *Show me retrieval quality on five test queries.*
- **M3** — LangGraph pipeline end to end, deterministic scoring, grounding check. *Show me a full JSON brief.*
- **M4** — Streamlit UI, all four tabs, SQLite persistence.
- **M5** — eval harness, golden set, results table in README.
- **M6** — deploy to Streamlit Community Cloud or HF Spaces, write the README, prepare a 90-second demo script.

## 11. Definition of done

- Runs from a clean clone in under 5 commands.
- Live public URL.
- Citation validity ≥ 90% on the golden set.
- Correctly abstains on all 3 obscure-company cases.
- README shows real eval numbers.
- Total spend: $0.
- Nothing in the repo violates a site's terms of service.

## 12. Hybrid local + cloud inference (my hardware)

I have an **RTX 2060 6GB** and 16GB DDR5. Turing architecture: FP16 tensor cores, **no BF16, no FlashAttention-2**. Use GGUF via Ollama or llama.cpp. Do not use vLLM.

**VRAM budget.** The OS and browser take 0.8–1.5GB, leaving ~4.5–5GB usable. The LLM gets that space exclusively. Nothing else may occupy VRAM.

Route work by whether it needs judgment, not by convenience:

**Local — CPU only (must not touch VRAM):**
- Embeddings — `bge-small-en-v1.5` via fastembed, ONNX on CPU (~130MB)
- **Reranking** — `bge-reranker-base` as an ONNX int8 cross-encoder over the top-20 retrieved chunks before they reach the LLM. Add this to the RAG step in §6.3; it is the cheapest available quality win and costs a few hundred ms on CPU.
- Deduplication, date normalisation, keyword tagging — plain Python, no model.

**Local — GPU (Ollama):**
- Per-document signal extraction only. One job posting or article in, one normalised `Signal` JSON out. Use Ollama's `format` parameter with an explicit JSON schema, then validate with Pydantic and retry once on failure.

**Cloud free tier (Gemini → Groq → Cerebras):**
- Product-line mapping
- Final brief synthesis and outreach draft
- Eval judge — **must** be a hosted model, never the local one. A 4B model grading a 4B model measures nothing.

**Model selection at 6GB:** start with `phi4-mini` (~2.5–3GB Q4_K_M, most predictable structured output at this tier). Alternate: `qwen3:4b`. Cap context at 8K — context length is the binding constraint here, not weights. Chunk long job postings before extraction rather than feeding whole pages.

**Environment setup — put these in the README so the demo is reproducible:**
- Disable NVIDIA's CUDA sysmem fallback (Control Panel → Manage 3D Settings → *CUDA – Sysmem Fallback Policy* → **Prefer No Sysmem Fallback**). Otherwise VRAM overruns silently spill into system RAM and manifest as a ~10x slowdown rather than an error.
- Try `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0`. Verify with `ollama ps` that it actually engaged on Turing; do not assume.
- Set `OLLAMA_NUM_PARALLEL=2`. Higher values make parallel slots contend for KV cache at this VRAM tier.

**Latency budget — design around this from Milestone 1.** Expect 30–45 tok/s. At ~150 output tokens per extraction that is ~4s per document; 40 documents is ~2.5 minutes per company, which is acceptable for a real run and unacceptable for a 90-second video. Two required mitigations:

1. **Deterministic pre-filter before any LLM call.** Keyword-match each fetched document against the domain vocabulary in §4, rank by match strength and recency, and send only the top 12 to the model. Cuts local inference load by roughly two-thirds. Record the filter's decisions so the UI can show what was skipped and why.
2. **Persistent result cache keyed on `(domain, date)`.** Pre-warm the demo companies so a live walkthrough returns instantly. Surface `cache_hit` in the UI rather than hiding it — an honest cache indicator is better than a mysteriously fast demo.

**Instrument the split.** Track and display in `run_stats`: calls served locally vs. remotely, local tok/s, and remote quota consumed. Target ≥90% of calls served locally. Put the resulting figure in the README — "N cloud calls per account brief" is the headline engineering result of this project, because the real constraint on free tiers is requests-per-day, not price.

Implement this as routing inside the existing provider abstraction from §6.1, not as a parallel code path. `llm.complete()` takes a `tier` argument (`"extraction"` or `"judgment"`) and routes accordingly, with local failing over to cloud if Ollama is unreachable so the demo still runs on a machine without a GPU.

## 13. How to work with me

Ask before assuming. If a requirement here is wrong, badly scoped, or would take longer than it's worth, say so — I would rather cut scope than ship something slow and broken. If you think a different architecture is better, argue for it before building it.

Stop at every milestone and show me output. Start with Milestone 0 now, and before you write code, tell me what you'd change about this spec.
