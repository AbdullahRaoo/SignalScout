"""SQLite storage — run history, human review decisions, eval results, brief cache.

Plain stdlib sqlite3; no ORM, no server. The database file is gitignored.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any, Optional

from ..config import PROJECT_ROOT
from ..models import Brief

DB_PATH = PROJECT_ROOT / "signalscout.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id        TEXT PRIMARY KEY,
    company       TEXT NOT NULL,
    domain        TEXT,
    tier          TEXT,
    total         INTEGER,
    latency_ms    INTEGER,
    provider      TEXT,
    local_calls   INTEGER,
    remote_calls  INTEGER,
    cache_hits    INTEGER,
    generated_at  TEXT,
    brief_json    TEXT NOT NULL,
    evidence_json TEXT,
    review_status TEXT DEFAULT 'pending',
    review_note   TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS brief_cache (
    cache_key  TEXT PRIMARY KEY,   -- (domain|company, YYYY-MM-DD)
    run_id     TEXT NOT NULL,
    cached_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS eval_runs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    ran_at       TEXT NOT NULL,
    model        TEXT,
    results_json TEXT NOT NULL
);
"""


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path or DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


# ---- runs -----------------------------------------------------------------

def save_run(brief: Brief, evidence: Optional[dict] = None,
             conn: Optional[sqlite3.Connection] = None) -> None:
    own = conn is None
    conn = conn or connect()
    st = brief.run_stats
    conn.execute(
        """INSERT OR REPLACE INTO runs (run_id, company, domain, tier, total,
             latency_ms, provider, local_calls, remote_calls, cache_hits,
             generated_at, brief_json, evidence_json, review_status)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (brief.run_id, brief.company, brief.resolved_domain, brief.fit_score.tier,
         brief.fit_score.total, st.latency_ms, st.provider_used, st.local_calls,
         st.remote_calls, st.cache_hits, brief.generated_at,
         brief.model_dump_json(), json.dumps(evidence or {}), brief.review_status),
    )
    conn.commit()
    if own:
        conn.close()


def list_runs(limit: int = 50, conn: Optional[sqlite3.Connection] = None) -> list[dict]:
    own = conn is None
    conn = conn or connect()
    rows = conn.execute(
        """SELECT run_id, company, tier, total, latency_ms, provider,
                  local_calls, remote_calls, generated_at, review_status
           FROM runs ORDER BY generated_at DESC LIMIT ?""", (limit,)).fetchall()
    out = [dict(r) for r in rows]
    if own:
        conn.close()
    return out


def get_run(run_id: str, conn: Optional[sqlite3.Connection] = None) -> Optional[dict]:
    own = conn is None
    conn = conn or connect()
    row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    out = dict(row) if row else None
    if own:
        conn.close()
    return out


def set_review(run_id: str, status: str, note: str = "",
               conn: Optional[sqlite3.Connection] = None) -> None:
    own = conn is None
    conn = conn or connect()
    conn.execute("UPDATE runs SET review_status = ?, review_note = ? WHERE run_id = ?",
                 (status, note, run_id))
    conn.commit()
    if own:
        conn.close()


# ---- brief cache, keyed on (company, date) --------------------------------

def _key(company: str, domain: str = "") -> str:
    return f"{(domain or company).lower()}|{date.today().isoformat()}"


def cache_brief(brief: Brief, conn: Optional[sqlite3.Connection] = None) -> None:
    own = conn is None
    conn = conn or connect()
    conn.execute("INSERT OR REPLACE INTO brief_cache VALUES (?,?,datetime('now'))",
                 (_key(brief.company, brief.resolved_domain), brief.run_id))
    conn.commit()
    if own:
        conn.close()


def cached_brief(company: str, domain: str = "",
                 conn: Optional[sqlite3.Connection] = None) -> Optional[Brief]:
    """Return today's brief for this company, if one was already produced."""
    own = conn is None
    conn = conn or connect()
    row = conn.execute("SELECT run_id FROM brief_cache WHERE cache_key = ?",
                       (_key(company, domain),)).fetchone()
    brief = None
    if row:
        run = get_run(row["run_id"], conn=conn)
        if run:
            brief = Brief.model_validate_json(run["brief_json"])
    if own:
        conn.close()
    return brief


# ---- eval -----------------------------------------------------------------

def save_eval(results: dict[str, Any], model: str = "",
              conn: Optional[sqlite3.Connection] = None) -> None:
    own = conn is None
    conn = conn or connect()
    conn.execute("INSERT INTO eval_runs (ran_at, model, results_json) "
                 "VALUES (datetime('now'), ?, ?)", (model, json.dumps(results)))
    conn.commit()
    if own:
        conn.close()


def latest_eval(conn: Optional[sqlite3.Connection] = None) -> Optional[dict]:
    """Latest eval from SQLite, falling back to the committed results file.

    A fresh deploy has no database, so without the fallback the Eval tab would
    be empty on the hosted demo even though the numbers exist in the repo.
    """
    own = conn is None
    conn = conn or connect()
    row = conn.execute("SELECT * FROM eval_runs ORDER BY id DESC LIMIT 1").fetchone()
    out = None
    if row:
        out = {"ran_at": row["ran_at"], "model": row["model"],
               "results": json.loads(row["results_json"])}
    if own:
        conn.close()
    return out or _eval_from_file()


def _eval_from_file() -> Optional[dict]:
    path = PROJECT_ROOT / "data" / "eval_results.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    return {"ran_at": f"{data.get('ran_at', '?')} (shipped with repo)",
            "model": data.get("model", ""), "results": data.get("results", {})}
