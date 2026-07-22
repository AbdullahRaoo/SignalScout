"""Retrieve solution context for an observed signal: search then rerank."""

from __future__ import annotations

from .embed import embed_query
from .index import KeysightIndex
from .rerank import rerank


def retrieve_solution_context(query: str, top_k: int = 5, candidates: int = 20) -> list[dict]:
    """Bi-encoder search over the index, then cross-encoder rerank (§12)."""
    idx = KeysightIndex()
    hits = idx.search(embed_query(query), top_k=candidates)
    return rerank(query, hits, top_k=top_k)
