# 90-second demo script

Record with OBS at 1280x720. Have the app already running and the three demo
companies pre-warmed (`python scripts/prewarm.py`) so nothing waits on network.

---

**0:00-0:12 — What it is**

> "SignalScout takes a company and returns an account brief a sales engineer
> could act on today. Everything you'll see is public data, and every claim
> carries a live source link."

Show the Scout tab with `anduril.com` typed in. Click **Scout this account**.

---

**0:12-0:35 — A real brief**

Brief renders: **Tier A, 81/100**.

> "Eleven signals, each one a live URL. It found they're hiring flight-test and
> hardware-verification engineers, mapped that to aerospace and defence test,
> and scored it."

Click one source link — a real Greenhouse posting opens.

> "The model never writes a URL. It returns a document index and a sentence;
> the code attaches the URL from the fetch. A fabricated citation is
> structurally impossible."

---

**0:35-0:55 — The part that matters: it abstains**

Type `Blorptech Instrument Works`. Run.

> "Now a company that doesn't exist."

Big banner: **INSUFFICIENT EVIDENCE — abstained**.

> "Four of four subscores had no cited evidence, so it refuses to assign a tier
> and withholds the outreach draft. That rule is Python, not a prompt — the
> model can't talk its way past it."

Then run `Sweetgreen`:

> "And a restaurant chain is Tier C, not an abstention — because we *did* read
> twelve postings and concluded none were relevant. 'I found nothing' and
> 'there was nothing to find' are different answers."

---

**0:55-1:15 — Evidence and cost**

Evidence tab:

> "Every document fetched, including the fifty-five the deterministic
> pre-filter skipped before spending a single LLM call — and why."

Point at the footer stats.

> "Four cloud calls per brief. On free tiers the binding constraint is
> requests-per-day, not price, so the pre-filter and batching matter more than
> token cost. Total spend on this project: zero."

---

**1:15-1:30 — Numbers**

Eval tab.

> "Twelve hand-labelled companies plus three that should abstain. Citation
> validity is the headline: the percentage of source URLs that still resolve
> and still contain the supporting text. The groundedness judge runs on Groq —
> a different provider than the Gemini model that wrote the brief, because a
> model grading itself measures nothing."

> "It obeys robots.txt, which is why there's no Google News and no Keysight
> crawl — both block automated clients, so it degrades to an abstention
> instead of pretending."

---

## Pre-recording checklist

- [ ] `python scripts/verify_keys.py` — both providers healthy
- [ ] `python scripts/prewarm.py` — demo companies cached
- [ ] `pytest -q` — green (shows in a terminal split if you want)
- [ ] Eval tab populated (`python eval/run_eval.py`)
- [ ] Browser zoom 110%, dark theme
