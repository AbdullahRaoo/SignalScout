# SignalScout

A GTM signal-to-action agent. Give it a company, it returns an account brief a
sales engineer could act on today — where **every claim carries a live source
URL**, and where the agent **abstains instead of guessing** when the evidence
isn't there.

Built for an electronic test & measurement context (oscilloscopes, protocol
analysers, RF and semiconductor test) selling into 5G/6G, automotive/EV,
semiconductor, aerospace & defence, and quantum.

**Total infrastructure spend: $0.** No paid APIs, no paid hosting, no credit
card anywhere.

---

## What makes it different

**1. It abstains.** Any subscore with zero supporting cited URLs is set to `0`.
If two or more subscores are unsupported, the brief returns
`tier: "insufficient_evidence"`, explains what was missing, and withholds the
outreach draft. This is enforced in [`scoring.py`](src/signalscout/pipeline/scoring.py)
in Python — not in a prompt — so the model cannot talk its way past it.

It also distinguishes two things that look identical but aren't:

| Situation | Result |
|---|---|
| Read 12 public postings, none were technically relevant | **Tier C** — a confident poor fit |
| Found no documents at all | **insufficient_evidence** — we genuinely cannot tell |

**2. Citations cannot be fabricated.** The model never emits a URL. It returns
a *document index* plus its own one-sentence summary; the code attaches the
`source_url` and `observed_date` from the fetched document's own metadata
([`extract.py`](src/signalscout/pipeline/extract.py)). A hallucinated citation
is structurally impossible. Claims whose URL doesn't resolve are dropped before
scoring.

**3. It obeys robots.txt, even when that costs coverage.** Two sources named in
the original spec were dropped after checking:

- **Google News RSS** — `news.google.com/robots.txt` is `Disallow: /` for all
  agents. Replaced with [GDELT](https://www.gdeltproject.org/), which is built
  for programmatic access *and* returns canonical publisher URLs (better for
  citation validity — no `google.com` redirect links).
- **Crawling keysight.com** — the site, its sitemaps and its blog all sit behind
  a Cloudflare bot challenge that returns HTTP 403 to well-behaved clients.
  Retrying until a request slips through is evasion, so we didn't. See
  [Solution index](#solution-index) below.

**4. The cost is instrumented.** On free tiers the binding constraint is
**requests per day**, not price. A deterministic keyword pre-filter screens
every fetched document and sends only the top 12 to a model, so a full brief
costs **~4 cloud calls** (measured, see run stats in the UI footer).

---

## Architecture

```
resolve_company
  -> gather_signals      jobs (Greenhouse/Lever/Ashby) | news (GDELT)
                         | filings (SEC EDGAR) | facts (Wikipedia)
  -> prefilter           deterministic keyword + recency ranking, NO LLM
  -> extract_signals     LLM, extraction tier -> local Ollama first
  -> check_grounding     drop any claim whose source_url doesn't resolve
  -> map_to_product_lines LLM, judgment tier, grounded in the RAG index
  -> score_fit           deterministic Python — the LLM does no arithmetic
  -> draft_action        LLM, judgment tier
```

Grounding runs **before** scoring (the original spec placed it after) — a score
computed from a claim that is then dropped would be stale.

### Provider routing

One interface, `llm.complete(messages, schema=..., tier=...)`:

| Tier | Route |
|---|---|
| `extraction` | Ollama `phi4-mini` (local GPU) → Gemini → Groq → Cerebras |
| `judgment` | Gemini → Groq → Cerebras |
| eval judge | **must** differ from the generator (Groq grades Gemini's briefs) |

429/5xx triggers exponential backoff, then failover to the next provider.
Structured output is JSON-schema-constrained, validated with Pydantic, with one
repair retry before failing over. Ollama is probed **once per run** — on a
machine with no GPU the local hop is skipped entirely rather than failing on
every document (this alone took a brief from 271s/14 calls to 53s/4 calls).

### Solution index

A local RAG index (fastembed `bge-small-en-v1.5`, ONNX on **CPU only** so the
6GB GPU budget stays free for Ollama) in Milvus Lite, with a cross-encoder
rerank over the top-20 candidates. The built index is committed, so a clean
clone starts instantly.

> **Provenance, stated plainly:** keysight.com could not be crawled (bot
> protection, above), so the index is a **curated summary of public,
> category-level test & measurement information** — not scraped content, and
> containing no internal product data, pricing, roadmap, or invented
> specifications. It is **unofficial and not affiliated with or endorsed by
> Keysight Technologies**. These chunks provide mapping context only; they are
> never cited as evidence in a brief.

---

## Results

<!-- EVAL_TABLE_START -->
Run 2026-07-22 UTC · generator `gemini-flash-latest` · judge `llama-3.3-70b-versatile` (Groq)

> **⚠ This run is not a valid measurement of agent quality, and is published
> as-is rather than quietly re-rolled.** The free-tier quota was exhausted
> partway through: Gemini hit its daily request cap, every call fell through to
> Groq, and Groq's 12,000 tokens/minute bucket then began refusing extraction
> calls. **A company whose extraction call never returned is indistinguishable
> from one with no evidence** — it reports `insufficient_evidence`. So the tier
> and groundedness numbers below measure provider quota, not judgement.

| Metric | Result | Meaningful? |
|---|---|---|
| **Citation validity** (resolves AND still supports the claim) | **91%** (32/35) | ✅ yes — computed only from claims that were produced |
| Abstention correctness (3 obscure companies) | **3/3** | ✅ yes |
| Tier accuracy (vs hand labels) | 3/12 | ❌ no — 8 runs lost their extraction call to rate limits |
| Groundedness (judge = Groq) | 0% | ❌ no — the judge was rate-limited too and returned nothing |
| Latency p50 / p95 | 298s / 428s | ❌ no — dominated by waiting out token buckets |
| Avg tokens per run | 2,346 | ✅ yes |

Per-company runs that **completed without a provider failure** — the honest
signal about quality:

| Company | Expected | Got | Score | Citations valid |
|---|---|---|---|---|
| Anduril | AB | **A** (73) | ✅ | 6/6 |
| Astranis | AB | **A** (72) | ✅ | 11/11 |
| PsiQuantum | AB | **A** (80) | ✅ | 9/12 |
| Blorptech Instrument Works | abstain | **insufficient_evidence** | ✅ | — |
| Kestrel Fabrication Partners | abstain | **insufficient_evidence** | ✅ | — |
| Halbern Precision Holdings | abstain | **insufficient_evidence** | ✅ | — |

An earlier run on fresh quota (before exhaustion) scored Lucid Motors **A (73)
with 7/7 citations** and Astranis **A (80) with 11/11**, so the failures above
are quota, not judgement.

<details><summary>Full degraded run (all 15 cases)</summary>

| Company | Expected | Got | Score | Citations | Note |
|---|---|---|---|---|---|
| Anduril | AB | A | 73 | 6/6 | ok |
| Astranis | AB | A | 72 | 11/11 | ok |
| PsiQuantum | AB | A | 80 | 9/12 | ok |
| Lucid Motors | AB | insufficient_evidence | 15 | 0/0 | extraction rate-limited |
| Lightmatter | AB | C | 46 | 5/5 | partial extraction (board has 66 roles) |
| Astera Labs | AB | insufficient_evidence | 10 | 0/0 | extraction rate-limited |
| Sweetgreen | C | insufficient_evidence | 15 | 0/0 | extraction rate-limited |
| Stitch Fix | C | insufficient_evidence | 15 | 0/0 | extraction rate-limited |
| Chime | C | insufficient_evidence | 0 | 0/0 | extraction rate-limited |
| Flexport | C | B | 50 | 1/1 | thin extraction |
| Instacart | C | insufficient_evidence | 15 | 0/0 | extraction rate-limited |
| Glossier | C | insufficient_evidence | 0 | 0/0 | extraction rate-limited |
| Blorptech Instrument Works | abstain | insufficient_evidence | 0 | — | ok |
| Kestrel Fabrication Partners | abstain | insufficient_evidence | 0 | — | ok |
| Halbern Precision Holdings | abstain | insufficient_evidence | 0 | — | ok |

</details>

**The harness now detects this itself.** `run_eval.py` flags any run whose LLM
call failed, reports `degraded_runs`, and prints a loud warning that the run is
not publishable rather than presenting the number as a result. Re-run on fresh
quota for clean tier accuracy:

```bash
python eval/run_eval.py
```

**What this actually demonstrates:** two free tiers were exhausted by a
15-company evaluation. That is the real constraint on this architecture, and it
is why the pre-filter and cloud-call budget matter more than token price.
<!-- EVAL_TABLE_END -->

---

## Setup

```bash
python -m venv .venv && .venv/Scripts/activate   # Linux/mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                              # add your free Gemini + Groq keys
python scripts/verify_keys.py                     # confirms both keys + shows failover working
streamlit run app/streamlit_app.py
```

Free keys, no credit card: [Google AI Studio](https://aistudio.google.com/app/apikey)
and [Groq](https://console.groq.com/keys).

Other entry points:

```bash
python -m signalscout.pipeline.graph --company anduril.com   # full JSON brief
python scripts/collect_demo.py anduril.com sweetgreen        # raw signals
python scripts/rag_demo.py                                   # retrieval quality
python scripts/prewarm.py                                    # cache demo companies
python eval/run_eval.py                                      # full eval
pytest -q                                                    # tests
```

### Optional: local GPU inference

Without Ollama everything runs in the cloud and the app works fine. With it,
per-document extraction moves to your GPU.

```bash
ollama pull phi4-mini      # ~2.5-3GB Q4_K_M, predictable structured output at 6GB
```

On an RTX 2060 (Turing: FP16 tensor cores, **no BF16, no FlashAttention-2**):

- Set *NVIDIA Control Panel → Manage 3D Settings → CUDA – Sysmem Fallback
  Policy* → **Prefer No Sysmem Fallback**. Otherwise VRAM overruns silently
  spill to system RAM and show up as a ~10x slowdown rather than an error.
- Try `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0`, then confirm
  with `ollama ps` that it actually engaged on Turing — don't assume.
- `OLLAMA_NUM_PARALLEL=2`; higher makes parallel slots contend for KV cache at
  this VRAM tier.
- Context is the binding constraint, not weights — cap at 8K.

---

## Observed free-tier limits

Measured, not quoted from docs (July 2026):

| Provider | Model | Observed |
|---|---|---|
| Google AI Studio | `gemini-flash-latest` | ~2.0s/call. **`gemini-2.5-flash` and `-lite` now 404 for new accounts**; `gemini-2.0-flash` was already quota-exhausted. `gemini-flash-latest` tracks the current free Flash. |
| Groq | `llama-3.3-70b-versatile` | ~0.3s/call; headers report **1,000 req/day, 12,000 tokens/min** |
| GDELT | DOC 2.0 API | **1 request / 5 seconds**, and it 429s for a long window once tripped |
| SEC EDGAR | submissions API | ~10 req/s, requires a descriptive User-Agent with contact email |

**Free tiers generally train on your inputs. Only public data goes through this
system.**

---

## Limitations

- **News coverage is the weak link.** GDELT's rate limit is strict and it
  blocks aggressively once tripped; news then degrades to an abstention. Hiring
  signals (job boards) and SEC filings carry most briefs.
- **The solution index is curated, not crawled** (~24 chunks over 8 solution
  areas), for the bot-protection reason above. It's enough to map signals to a
  solution area but it is not a product catalogue.
- **Job-board discovery is heuristic.** We try slug candidates
  (`anduril` → `andurilindustries`); a company on an ATS we don't support, or
  with an unguessable token, yields no hiring signals and says so.
- **Company scale needs a Wikipedia infobox.** Wikipedia's `/w/api.php` and
  `/api/` are robots-disallowed, so we parse article pages directly. Companies
  without an infobox get `company_scale: 0` and an abstention.
- **The company's own website is not crawled.** The original spec listed a
  `/careers` + `/news` + `/about` collector via httpx/trafilatura; it isn't
  built, so those dependencies were dropped rather than shipped unused. Signals
  come from job boards, GDELT, SEC EDGAR and Wikipedia.
- **`insufficient_evidence` is deliberately easy to trigger.** That's the
  point, but it means a real company with a thin public footprint may abstain.
- **The deployed public URL runs cloud-only** — Streamlit Community Cloud has
  no GPU, so the local-inference split applies to a laptop run, not the hosted
  demo.
- Tier A/B is treated as one bucket in the eval; splitting them would measure
  prompt tuning, not usefulness.

---

## Testing

```
pytest -q
```

Covers the scoring arithmetic, the zero-citation rule (including
`insufficient_evidence`), the Tier-C vs abstention distinction, provider
failover (429 → next provider, fatal → skip, all-fail → typed error), local/
cloud extraction routing, schema validation with repair retry, and robots.txt
compliance — including that a blocked URL never touches the network.

---

## Disclaimers

- **Public data only.** No purchased data, no leaked data, no logged-in pages,
  and **never LinkedIn**.
- The Keysight solution index is an **unofficial curated summary of public
  product-category information, not affiliated with or endorsed by Keysight
  Technologies**.
- All fetches obey `robots.txt`, are rate-limited to ≤1 request/second per
  domain (6s for GDELT), identify themselves with a real User-Agent and contact
  email, and are cached for 24h.
