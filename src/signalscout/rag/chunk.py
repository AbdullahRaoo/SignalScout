"""Word-based chunking (~500 tokens) with overlap.

We approximate tokens with words (~0.75 words/token for English prose); exact
token counts are not worth a tokenizer dependency for indexing product pages.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Chunk:
    text: str
    url: str
    title: str
    idx: int


def split_text(text: str, target_words: int = 380, overlap_words: int = 60) -> list[str]:
    words = text.split()
    if not words:
        return []
    if len(words) <= target_words:
        return [" ".join(words)]

    step = max(1, target_words - overlap_words)
    chunks = []
    for start in range(0, len(words), step):
        piece = words[start:start + target_words]
        if len(piece) < 40 and chunks:  # don't emit a runt tail
            break
        chunks.append(" ".join(piece))
        if start + target_words >= len(words):
            break
    return chunks


def chunk_page(text: str, url: str, title: str) -> list[Chunk]:
    return [Chunk(text=t, url=url, title=title, idx=i)
            for i, t in enumerate(split_text(text))]
