"""Build the Keysight solution index: chunk -> embed (CPU) -> Milvus Lite.

Run:  python -m signalscout.rag.build_index
The resulting index is committed so a clean clone starts instantly.
"""

from __future__ import annotations

from .chunk import split_text
from .embed import embed_passages
from .index import KeysightIndex
from .solution_corpus import corpus_documents


def build() -> int:
    rows = []
    for doc in corpus_documents():
        # Small chunks: each corpus paragraph is already topically tight.
        for piece in split_text(doc["text"], target_words=160, overlap_words=30):
            rows.append({
                "text": piece,
                "url": doc["url"],
                "title": doc["title"],
                "solution_area": doc["solution_area"],
            })

    vectors = embed_passages([r["text"] for r in rows])
    for r, v in zip(rows, vectors):
        r["vector"] = v

    idx = KeysightIndex()
    n = idx.rebuild(rows)
    return n


if __name__ == "__main__":
    count = build()
    print(f"indexed {count} chunks into {KeysightIndex().path}")
