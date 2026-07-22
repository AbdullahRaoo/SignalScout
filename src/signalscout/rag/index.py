"""Milvus Lite vector store — embedded, single local path, no server.

Runs on Windows with pymilvus 3.x + the milvus-lite package. The built index is
committed to the repo so a clean clone can run the demo without a rebuild.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..config import DATA_DIR
from .embed import DIM

COLLECTION = "keysight_solutions"
DEFAULT_PATH = DATA_DIR / "keysight_index" / "keysight.db"


class KeysightIndex:
    def __init__(self, path: Optional[Path] = None, dim: int = DIM):
        from pymilvus import MilvusClient

        self.path = Path(path or DEFAULT_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.dim = dim
        self.client = MilvusClient(uri=str(self.path))
        self._loaded = False

    def _ensure_loaded(self) -> None:
        """pymilvus 3.x releases collections on open; search needs an explicit load."""
        if not self._loaded:
            self.client.load_collection(COLLECTION)
            self._loaded = True

    def rebuild(self, rows: list[dict]) -> int:
        """rows: [{text, url, title, solution_area, vector}] — drops any existing data."""
        if self.client.has_collection(COLLECTION):
            self.client.drop_collection(COLLECTION)
        self.client.create_collection(
            collection_name=COLLECTION,
            dimension=self.dim,
            metric_type="COSINE",
            auto_id=False,
        )
        payload = [{"id": i, **r} for i, r in enumerate(rows)]
        self.client.insert(COLLECTION, payload)
        return len(payload)

    def search(self, query_vector: list[float], top_k: int = 20) -> list[dict]:
        if not self.client.has_collection(COLLECTION):
            return []
        self._ensure_loaded()
        hits = self.client.search(
            COLLECTION,
            data=[query_vector],
            limit=top_k,
            output_fields=["text", "url", "title", "solution_area"],
        )
        out = []
        for h in hits[0]:
            ent = h.get("entity", {}) or {}
            out.append({
                "text": ent.get("text", ""),
                "url": ent.get("url", ""),
                "title": ent.get("title", ""),
                "solution_area": ent.get("solution_area", ""),
                "score": h.get("distance", 0.0),
            })
        return out

    def count(self) -> int:
        if not self.client.has_collection(COLLECTION):
            return 0
        return self.client.get_collection_stats(COLLECTION).get("row_count", 0)
