"""Locate a piece of text in a Document: exactly first, then approximately."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .pdftext import Document, compact, words_of

MAX_CANDIDATES = 25


@dataclass
class Located:
    """Where a piece of text sits in the PDF, as compact character offsets."""

    start: int
    end: int
    score: float = 1.0
    diff: list[tuple[str, str]] = field(default_factory=list)

    @property
    def exact(self) -> bool:
        return self.score >= 1.0


def find_exact(doc: Document, text: str) -> list[Located]:
    """Every exact occurrence of ``text``, ignoring case, accents, spacing and punctuation."""
    needle = compact(text)
    if not needle:
        return []
    found: list[Located] = []
    position = doc.compact.find(needle)
    while position != -1:
        found.append(Located(position, position + len(needle)))
        position = doc.compact.find(needle, position + 1)
    return found


def _index(doc: Document) -> dict[str, list[int]]:
    cached = getattr(doc, "_word_index", None)
    if cached is None:
        cached = defaultdict(list)
        for i in range(len(doc.tokens)):
            cached[doc.token_text(i)].append(i)
        doc._word_index = cached  # type: ignore[attr-defined]
    return cached


def find_fuzzy(doc: Document, text: str) -> Located | None:
    """The closest passage to ``text``, scored from 0 to 1 by matching words.

    Candidate positions come from the rarest words of ``text``; each one is
    compared word by word, so a changed number or a missing "not" lowers the
    score and shows up in ``diff``.
    """
    wanted = words_of(text)
    if not wanted or not doc.tokens:
        return None
    index = _index(doc)
    votes: dict[int, float] = defaultdict(float)
    for offset, word in enumerate(wanted):
        positions = index.get(word, [])
        if not positions:
            continue
        weight = 1.0 / len(positions)
        for position in positions:
            votes[position - offset] += weight
    if not votes:
        return None

    best: tuple[float, int, int] | None = None
    candidates = sorted(votes, key=votes.__getitem__, reverse=True)[:MAX_CANDIDATES]
    slack = max(3, len(wanted) // 4)
    for start in candidates:
        lo = max(0, start - slack)
        hi = min(len(doc.tokens), start + len(wanted) + slack)
        window = [doc.token_text(i) for i in range(lo, hi)]
        blocks = [
            b for b in SequenceMatcher(None, wanted, window, autojunk=False).get_matching_blocks() if b.size
        ]
        if not blocks:
            continue
        first, last = blocks[0].b, blocks[-1].b + blocks[-1].size
        # words of the quote missing at either end still stand for words in the PDF
        first = max(0, first - blocks[0].a)
        last = min(len(window), last + len(wanted) - (blocks[-1].a + blocks[-1].size))
        matched = sum(b.size for b in blocks)
        score = 2 * matched / (len(wanted) + (last - first))
        if best is None or score > best[0]:
            best = (score, lo + first, lo + last)

    if best is None:
        return None
    score, first_token, end_token = best
    found = [doc.token_text(i) for i in range(first_token, end_token)]
    shown = [doc.shown(*doc.tokens[i]) for i in range(first_token, end_token)]
    diff: list[tuple[str, str]] = []
    original = text_words(text)
    for tag, a1, a2, b1, b2 in SequenceMatcher(None, wanted, found, autojunk=False).get_opcodes():
        if tag != "equal":
            diff.append((" ".join(original[a1:a2]), " ".join(shown[b1:b2])))
    return Located(doc.tokens[first_token][0], doc.tokens[end_token - 1][1], round(score, 3), diff)


def text_words(text: str) -> list[str]:
    """The words of ``text`` as written (same split as ``words_of``, without folding)."""
    folded = words_of(text)
    out: list[str] = []
    rest = text
    for word in folded:
        # walk the original text, taking as many letters/digits as the folded word needs
        piece, taken = "", 0
        i = 0
        while i < len(rest) and not compact(rest[i]):
            i += 1
        j = i
        while j < len(rest) and taken < len(word):
            taken += len(compact(rest[j]))
            j += 1
        piece = rest[i:j]
        out.append(piece or word)
        rest = rest[j:]
    return out


def locate(doc: Document, text: str, prefer_pages: tuple[int, ...] = ()) -> Located | None:
    """Exact match if there is one (on a preferred page when possible), else the closest passage."""
    exact = find_exact(doc, text)
    if exact:
        if prefer_pages:
            for hit in exact:
                if set(doc.pages_of(hit.start, hit.end)) & set(prefer_pages):
                    return hit
        return exact[0]
    return find_fuzzy(doc, text)
