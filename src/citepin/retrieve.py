"""Pick the passages of a PDF that best match a question (BM25, no embeddings needed)."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from .pdftext import Document, words_of


@dataclass(frozen=True)
class Passage:
    page: int
    text: str
    score: float = 0.0


def passages(doc: Document, size: int = 120, overlap: int = 30) -> list[Passage]:
    """Cut every page into overlapping chunks of about ``size`` words."""
    out: list[Passage] = []
    step = max(1, size - overlap)
    for number, page_text in enumerate(doc.page_texts, start=1):
        words = page_text.split()
        if not words:
            continue
        for start in range(0, max(1, len(words) - overlap), step):
            out.append(Passage(number, " ".join(words[start : start + size])))
    return out


def search(doc: Document, query: str, k: int = 5, k1: float = 1.5, b: float = 0.75) -> list[Passage]:
    """The ``k`` passages that best match ``query``, best first."""
    chunks = passages(doc)
    if not chunks:
        return []
    bags = [Counter(words_of(p.text)) for p in chunks]
    average = sum(sum(bag.values()) for bag in bags) / len(bags) or 1.0
    frequency = Counter(word for bag in bags for word in bag)
    terms = set(words_of(query))
    scored: list[Passage] = []
    for passage, bag in zip(chunks, bags, strict=True):
        length = sum(bag.values())
        score = 0.0
        for term in terms:
            tf = bag.get(term, 0)
            if not tf:
                continue
            idf = math.log(1 + (len(bags) - frequency[term] + 0.5) / (frequency[term] + 0.5))
            score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / average))
        if score > 0:
            scored.append(Passage(passage.page, passage.text, round(score, 4)))
    scored.sort(key=lambda p: (-p.score, p.page))
    return scored[:k]
