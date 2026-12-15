"""Check each claim of an answer against a PDF and give it a verdict."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .claims import NUMBER, Claim, extract, number_values
from .match import Located, locate
from .pdftext import Document, Rect

VERIFIED = "verified"
CLOSE = "close"
WRONG_PAGE = "wrong_page"
NOT_FOUND = "not_found"
VERDICTS = (VERIFIED, CLOSE, WRONG_PAGE, NOT_FOUND)


@dataclass
class Result:
    claim: Claim
    verdict: str
    score: float = 0.0
    pages: list[int] = field(default_factory=list)
    rects: list[Rect] = field(default_factory=list)
    diff: list[tuple[str, str]] = field(default_factory=list)
    found: str = ""

    def to_dict(self) -> dict:
        return {
            "kind": self.claim.kind,
            "text": self.claim.text,
            "cited_pages": list(self.claim.pages),
            "verdict": self.verdict,
            "score": self.score,
            "found_pages": self.pages,
            "found_text": self.found,
            "differences": [{"answer": a, "pdf": b} for a, b in self.diff],
            "answer_span": [self.claim.start, self.claim.end],
        }


@dataclass
class Report:
    pdf: str
    page_count: int
    results: list[Result]

    def count(self, verdict: str) -> int:
        return sum(r.verdict == verdict for r in self.results)

    def failed(self, fail_on: tuple[str, ...]) -> bool:
        return any(r.verdict in fail_on for r in self.results)

    def to_dict(self) -> dict:
        return {
            "pdf": self.pdf,
            "pages": self.page_count,
            "summary": {v: self.count(v) for v in VERDICTS},
            "claims": [r.to_dict() for r in self.results],
        }


def _physical(pages: tuple[int, ...], offset: int) -> tuple[int, ...]:
    return tuple(p - offset for p in pages)


def check_quote(doc: Document, claim: Claim, min_score: float = 0.8, page_offset: int = 0) -> Result:
    """Look for every part of a quote; the weakest part decides the verdict."""
    cited = _physical(claim.pages, page_offset)
    hits: list[Located] = []
    for segment in claim.segments:
        hit = locate(doc, segment, cited)
        if hit is None:
            return Result(claim, NOT_FOUND)
        hits.append(hit)

    score = min(h.score for h in hits)
    pages: list[int] = []
    rects: list[Rect] = []
    for hit in hits:
        for page in doc.pages_of(hit.start, hit.end):
            if page not in pages:
                pages.append(page)
        rects.extend(doc.rects(hit.start, hit.end))
    found = " … ".join(" ".join(doc.shown(*doc.tokens[i]) for i in _tokens_in(doc, h)) for h in hits)
    diff = [d for h in hits for d in h.diff]
    shown_pages = [p + page_offset for p in pages]

    if score < min_score:
        # keep the closest passage and its score for the JSON report, but point nowhere
        return Result(claim, NOT_FOUND, score, found=found)
    if score < 1.0:
        return Result(claim, CLOSE, score, shown_pages, rects, diff, found)
    if cited and not set(pages) & set(cited):
        return Result(claim, WRONG_PAGE, score, shown_pages, rects, [], found)
    return Result(claim, VERIFIED, score, shown_pages, rects, [], found)


def _tokens_in(doc: Document, hit: Located) -> range:
    first = next((i for i, (s, e) in enumerate(doc.tokens) if e > hit.start), 0)
    last = first
    while last < len(doc.tokens) and doc.tokens[last][0] < hit.end:
        last += 1
    return range(first, last)


PERCENT_WORDS = ("percent", "per cent", "por ciento", "porciento", "prozent", "pour cent")


def _number_index(doc: Document) -> list[tuple[frozenset, Rect, str, bool]]:
    """Every number printed in the PDF: its values, box, text and whether it is a percentage."""
    cached = getattr(doc, "_number_index", None)
    if cached is None:
        cached = []
        for i, word in enumerate(doc.words):
            following = " ".join(w.text for w in doc.words[i + 1 : i + 3]).lower()
            for match in NUMBER.finditer(word.text):
                values = number_values(match.group("value"))
                percent = bool(match.group("percent")) or following.startswith(PERCENT_WORDS)
                if values:
                    cached.append((values, word.rect, word.text, percent))
        doc._number_index = cached  # type: ignore[attr-defined]
    return cached


def check_number(doc: Document, claim: Claim, page_offset: int = 0) -> Result:
    """A number is verified when the same value is printed in the PDF (on the cited page, if any)."""
    percent = claim.text.rstrip().endswith("%")
    hits = [
        (rect, text)
        for values, rect, text, is_percent in _number_index(doc)
        if values & claim.values and (is_percent or not percent)
    ]
    if not hits:
        return Result(claim, NOT_FOUND)
    cited = set(_physical(claim.pages, page_offset))
    on_cited = [h for h in hits if h[0].page in cited]
    chosen = on_cited or hits
    pages: list[int] = []
    for rect, _ in chosen:
        if rect.page not in pages:
            pages.append(rect.page)
    verdict = WRONG_PAGE if cited and not on_cited else VERIFIED
    rects = [rect for rect, _ in chosen[:3]]
    found = re.sub(r"\s+", " ", chosen[0][1])
    return Result(claim, verdict, 1.0, [p + page_offset for p in pages], rects, [], found)


def check(
    doc: Document,
    answer: str,
    *,
    min_words: int = 3,
    min_score: float = 0.8,
    page_offset: int = 0,
    numbers: bool = True,
) -> Report:
    """Extract the claims of ``answer`` and check each one against ``doc``."""
    results: list[Result] = []
    for claim in extract(answer, min_words=min_words):
        if claim.kind == "quote":
            results.append(check_quote(doc, claim, min_score, page_offset))
        elif numbers:
            results.append(check_number(doc, claim, page_offset))
    return Report(doc.path, doc.page_count, results)
