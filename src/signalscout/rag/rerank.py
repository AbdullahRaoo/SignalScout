"""Cross-encoder reranking over the top-N retrieved chunks (ONNX, CPU).

The cheapest available quality win (§12): a bi-encoder retrieves broadly, then
a cross-encoder re-orders with full query-document attention. If the reranker
model is unavailable we degrade to the retriever's own ordering rather than
failing the run.
"""

from __future__ import annotations

from functools import lru_cache

MODEL_NAME = "Xenova/ms-marco-MiniLM-L-6-v2"


@lru_cache(maxsize=1)
def _encoder():
    try:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        return TextCrossEncoder(model_name=MODEL_NAME)
    except Exception:
        return None


def rerank(query: str, hits: list[dict], top_k: int = 5) -> list[dict]:
    """Re-order `hits` by cross-encoder relevance; falls back to input order."""
    if not hits:
        return []
    enc = _encoder()
    if enc is None:
        return hits[:top_k]
    try:
        scores = list(enc.rerank(query, [h["text"] for h in hits]))
    except Exception:
        return hits[:top_k]
    for h, s in zip(hits, scores):
        h["rerank_score"] = float(s)
    return sorted(hits, key=lambda h: h["rerank_score"], reverse=True)[:top_k]
