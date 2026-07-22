"""Structured JSONL logging of every LLM call.

One line per attempt appended to logs/llm-YYYYMMDD.jsonl. This is the whole
"tracing" story — no external service, readable by the Streamlit Runs tab.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from typing import Any

from ..config import LOGS_DIR

_lock = threading.Lock()


def log_call(record: dict[str, Any]) -> None:
    """Append one attempt record as a JSON line. Never raises."""
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        record = {"ts": datetime.now(timezone.utc).isoformat(), **record}
        path = LOGS_DIR / f"llm-{datetime.now(timezone.utc):%Y%m%d}.jsonl"
        with _lock, path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        # Logging must never take down a run.
        pass
