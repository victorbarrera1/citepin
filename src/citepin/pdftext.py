"""Read a PDF into a searchable form that remembers where every character is.

Two views of the same text are kept:

* ``compact``: every letter and digit of the document, folded (lowercase, no
  accents, ligatures split) and glued together with no spaces or punctuation.
  Exact search runs on it, so line breaks, hyphenation, curly quotes and extra
  spaces never cause a false "not found".
* ``tokens``: the same characters cut into words, for fuzzy search.

Each compact character keeps its page and box, so any match can be turned into
highlight rectangles.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pdfplumber

HYPHENS = "-­‐‑"
_ALNUM = re.compile(r"[^\W_]")


@dataclass(frozen=True)
class Rect:
    """A box on a page, in PDF points, measured from the top-left corner."""

    page: int
    x0: float
    top: float
    x1: float
    bottom: float


@dataclass(frozen=True)
class Word:
    """A word as printed in the PDF, with its box."""

    text: str
    rect: Rect


@dataclass
class Document:
    path: str
    page_sizes: list[tuple[float, float]]
    compact: str
    boxes: list[Rect]
    tokens: list[tuple[int, int]]
    words: list[Word] = field(default_factory=list)
    page_texts: list[str] = field(default_factory=list)
    display: str = ""
    word_of: list[int] = field(default_factory=list)
    hyphen_breaks: frozenset[int] = frozenset()

    @property
    def page_count(self) -> int:
        return len(self.page_sizes)

    def token_text(self, index: int) -> str:
        start, end = self.tokens[index]
        return self.compact[start:end]

    def shown(self, start: int, end: int) -> str:
        """The PDF's own letters for compact characters ``start:end``, with case and accents."""
        return self.display[start:end] if self.display else self.compact[start:end]

    def spaced(self, start: int, end: int) -> str:
        """The PDF's words that overlap compact characters ``start:end``, separated by spaces."""
        ends = getattr(self, "_token_ends", None)
        if ends is None:
            ends = [e for _, e in self.tokens]
            self._token_ends = ends
        first = bisect_right(ends, start)
        words: list[str] = []
        for token_start, token_end in self.tokens[first:]:
            if token_start >= end:
                break
            words.append(self.shown(token_start, token_end))
        return " ".join(words)

    def printed(self, start: int, end: int) -> str:
        """The PDF's own words, punctuation included, that hold compact characters ``start:end``."""
        if not self.word_of or not self.words:
            return self.spaced(start, end)
        indexes: list[int] = []
        for index in self.word_of[start:end]:
            if not indexes or indexes[-1] != index:
                indexes.append(index)
        text = ""
        for position, index in enumerate(indexes):
            word = self.words[index].text
            if position and indexes[position - 1] in self.hyphen_breaks:
                text = text[:-1] + word
            else:
                text = f"{text} {word}" if text else word
        return text

    def pages_of(self, start: int, end: int) -> list[int]:
        """Pages covered by compact characters ``start:end``, in order."""
        pages: list[int] = []
        for box in self.boxes[start:end]:
            if not pages or pages[-1] != box.page:
                pages.append(box.page)
        return pages

    def rects(self, start: int, end: int) -> list[Rect]:
        """Merge the boxes of compact characters ``start:end`` into one rectangle per line."""
        merged: list[Rect] = []
        for box in self.boxes[start:end]:
            last = merged[-1] if merged else None
            same_line = (
                last is not None
                and last.page == box.page
                and abs(last.top - box.top) < 0.5 * (box.bottom - box.top)
                and box.x0 >= last.x0 - 1
            )
            if same_line:
                merged[-1] = Rect(
                    box.page,
                    min(last.x0, box.x0),
                    min(last.top, box.top),
                    max(last.x1, box.x1),
                    max(last.bottom, box.bottom),
                )
            else:
                merged.append(box)
        return merged


def fold(text: str) -> str:
    """Lowercase, strip accents and split ligatures, keeping only what can be compared."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def compact(text: str) -> str:
    """The comparable letters and digits of ``text``, with nothing in between."""
    return "".join(_ALNUM.findall(fold(text)))


def words_of(text: str) -> list[str]:
    """Folded words of ``text``, split on anything that is not a letter or digit."""
    return re.findall(r"[^\W_]+", fold(text))


def _new_line(previous: dict, current: dict) -> bool:
    height = max(previous["bottom"] - previous["top"], 1.0)
    return current["top"] - previous["top"] > 0.5 * height


def build(path: str, pages: list[tuple[float, float, list[dict]]]) -> Document:
    """Build a Document from words as pdfplumber returns them (with ``chars``).

    ``pages`` holds ``(width, height, words)`` for each page, in order.
    """
    compact_chars: list[str] = []
    display_chars: list[str] = []
    boxes: list[Rect] = []
    tokens: list[tuple[int, int]] = []
    words: list[Word] = []
    page_texts: list[str] = []
    word_of: list[int] = []
    hyphen_breaks: set[int] = set()
    joined_to_previous = False

    for number, (_width, _height, page_words) in enumerate(pages, start=1):
        lines: list[str] = []
        for i, word in enumerate(page_words):
            text = "".join(c["text"] for c in word["chars"])
            rect = Rect(number, word["x0"], word["top"], word["x1"], word["bottom"])
            words.append(Word(text, rect))
            if i and not _new_line(page_words[i - 1], word) and lines:
                lines[-1] += " " + text
            else:
                lines.append(text)

            following = page_words[i + 1] if i + 1 < len(page_words) else None
            hyphen_break = (
                text[-1:] in HYPHENS
                and following is not None
                and _new_line(word, following)
                and following["text"][:1].islower()
            )
            if hyphen_break:
                hyphen_breaks.add(len(words) - 1)
            chars = word["chars"][:-1] if hyphen_break else word["chars"]

            token_start: int | None = None
            for char in chars:
                box = Rect(number, char["x0"], char["top"], char["x1"], char["bottom"])
                folded = fold(char["text"])
                for piece in folded:
                    if _ALNUM.match(piece):
                        if token_start is None:
                            token_start = len(compact_chars)
                            if joined_to_previous and tokens:
                                token_start = tokens.pop()[0]
                            joined_to_previous = False
                        compact_chars.append(piece)
                        display_chars.append(char["text"] if len(folded) == 1 else piece)
                        boxes.append(box)
                        word_of.append(len(words) - 1)
                    elif token_start is not None:
                        tokens.append((token_start, len(compact_chars)))
                        token_start = None
                        joined_to_previous = False
            if token_start is not None:
                tokens.append((token_start, len(compact_chars)))
            joined_to_previous = hyphen_break
        page_texts.append("\n".join(lines))

    return Document(
        path=path,
        page_sizes=[(w, h) for w, h, _ in pages],
        compact="".join(compact_chars),
        boxes=boxes,
        tokens=tokens,
        words=words,
        page_texts=page_texts,
        display="".join(display_chars),
        word_of=word_of,
        hyphen_breaks=frozenset(hyphen_breaks),
    )


def load(path: str | Path) -> Document:
    """Read the text layer of a PDF. Scanned PDFs need OCR first (for example ``ocrmypdf``)."""
    resolved = Path(path).resolve()
    stat = resolved.stat()
    return _load_cached(str(resolved), stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=8)
def _load_cached(path: str, _mtime: int, _size: int) -> Document:
    pages: list[tuple[float, float, list[dict]]] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            page_words = page.extract_words(return_chars=True, keep_blank_chars=False)
            pages.append((float(page.width), float(page.height), page_words))
    return build(path, pages)
