"""Local embeddings — bge-small-en-v1.5 via fastembed (ONNX, CPU only).

Must never touch VRAM: the GPU budget on a 6GB RTX 2060 belongs entirely to
the Ollama extraction model (§12).
"""

from __future__ import annotations

from functools import lru_cache

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIM = 384


@lru_cache(maxsize=1)
def _model():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=MODEL_NAME)


def embed_passages(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in _model().embed(texts)]


def embed_query(text: str) -> list[float]:
    """bge models want a retrieval instruction prefix on queries."""
    model = _model()
    try:
        return next(iter(model.query_embed(text))).tolist()
    except AttributeError:
        return next(iter(model.embed([text]))).tolist()
