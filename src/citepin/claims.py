"""Find the checkable claims in an answer: quoted text, numbers and the pages they cite."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .pdftext import words_of

QUOTE_PATTERNS = [
    re.compile(r"“([^”]+)”"),
    re.compile(r"«\s*([^»]+?)\s*»"),
    re.compile(r"„([^“”]+)[“”]"),
    re.compile(r'"([^"]+)"'),
]
BLOCKQUOTE = re.compile(r"(?:^[ \t]*>[ \t]?.*(?:\n|$))+", re.MULTILINE)
CODE = re.compile(r"```.*?```|`[^`\n]*`", re.DOTALL)
PAGE_REF = re.compile(
    r"(?<![\w])(?:pp?\.|pages?|pgs?\.?|p[áa]g(?:ina)?s?\.?|p(?=\d))\s*(\d{1,4})(?:\s*[-–]\s*(\d{1,4}))?",
    re.IGNORECASE,
)
ELLIPSIS = re.compile(r"\s*(?:\[\s*(?:\.\.\.|…)\s*\]|\(\s*(?:\.\.\.|…)\s*\)|\.\.\.|…)\s*")
NUMBER = re.compile(
    r"(?<![\w.,/-])"
    r"(?P<currency>US\$|CLP\s?\$|[$€£¥])?\s?"
    r"(?P<value>\d{1,3}(?:[,.\u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"(?P<percent>\s?%)?"
    r"(?![\w,.]\d)(?![^\W\d_])"
)
LIST_MARKER = re.compile(r"^[ \t]*(?:[-*+][ \t]+)?\d{1,3}[.)][ \t]", re.MULTILINE)
SENTENCE_END = re.compile(r"[.!?](?:\s|$)|\n")


@dataclass(frozen=True)
class Claim:
    """Something in the answer that can be checked against the PDF."""

    kind: str  # "quote" or "number"
    text: str
    start: int
    end: int
    pages: tuple[int, ...] = ()
    segments: tuple[str, ...] = ()
    values: frozenset[Decimal] = frozenset()

    @property
    def cited(self) -> str:
        if not self.pages:
            return ""
        if len(self.pages) == 1:
            return f"p.{self.pages[0]}"
        return f"pp.{self.pages[0]}-{self.pages[-1]}"


def number_values(raw: str) -> frozenset[Decimal]:
    """Every value a printed number could mean: ``1.500`` is 1500 in Chile and 1.5 in the US."""
    text = raw.replace(" ", "").replace(" ", "")
    candidates: set[str] = set()
    if "," in text and "." in text:
        decimal = "," if text.rfind(",") > text.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        candidates.add(text.replace(thousands, "").replace(decimal, "."))
    elif "," in text or "." in text:
        sep = "," if "," in text else "."
        groups = text.split(sep)
        if len(groups) > 2 or (len(groups) == 2 and len(groups[1]) == 3):
            candidates.add(text.replace(sep, ""))
        if len(groups) == 2:
            candidates.add(text.replace(sep, "."))
    else:
        candidates.add(text)
    values: set[Decimal] = set()
    for candidate in candidates:
        try:
            values.add(Decimal(candidate).normalize())
        except InvalidOperation:
            continue
    return frozenset(values)


def _mask(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in spans:
        for i in range(start, end):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def _pages(match: re.Match) -> tuple[int, ...]:
    first = int(match.group(1))
    last = int(match.group(2)) if match.group(2) else first
    if last < first or last - first > 50:
        last = first
    return tuple(range(first, last + 1))


def _sentence(text: str, start: int, end: int) -> tuple[int, int]:
    left = 0
    for match in SENTENCE_END.finditer(text, 0, start):
        left = match.end()
    right_match = SENTENCE_END.search(text, end)
    right = right_match.start() + 1 if right_match else len(text)
    return left, right


def _page_for(text: str, refs: list[re.Match], start: int, end: int) -> tuple[int, ...]:
    """The page cited right after a claim, or else elsewhere in the same sentence."""
    for ref in refs:
        if end <= ref.start() <= end + 40 and "\n\n" not in text[end : ref.start()]:
            return _pages(ref)
    left, right = _sentence(text, start, end)
    inside = [r for r in refs if left <= r.start() < right]
    after = [r for r in inside if r.start() >= end]
    if after:
        return _pages(after[0])
    if inside:
        return _pages(inside[-1])
    return ()


def extract(answer: str, min_words: int = 3) -> list[Claim]:
    """List the quotes and numbers of ``answer``, in the order they appear."""
    text = answer.replace("\r\n", "\n")
    text = _mask(text, [m.span() for m in CODE.finditer(text)])
    refs = list(PAGE_REF.finditer(text))
    claims: list[Claim] = []
    taken: list[tuple[int, int]] = []

    def free(start: int, end: int) -> bool:
        return all(end <= a or start >= b for a, b in taken)

    for block in BLOCKQUOTE.finditer(text):
        body = "\n".join(re.sub(r"^[ \t]*>[ \t]?", "", line) for line in block.group(0).splitlines())
        body_without_refs = PAGE_REF.sub(" ", body).strip(" \n—-–()[]")
        quote = " ".join(body_without_refs.split()).strip('“”"«» ')
        if len(words_of(quote)) >= min_words:
            start, end = block.span()
            claims.append(_quote(quote, start, end, text, refs))
            taken.append((start, end))

    for pattern in QUOTE_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span()
            quote = " ".join(match.group(1).split())
            if free(start, end) and len(words_of(quote)) >= min_words:
                claims.append(_quote(quote, start, end, text, refs))
                taken.append((start, end))

    masked = _mask(text, taken + [r.span() for r in refs] + [m.span() for m in LIST_MARKER.finditer(text)])
    for match in NUMBER.finditer(masked):
        raw = match.group(0).strip()
        digits = sum(ch.isdigit() for ch in match.group("value"))
        if digits < 2 and not match.group("currency") and not match.group("percent"):
            continue
        start, end = match.start("value"), match.end()
        claims.append(
            Claim(
                kind="number",
                text=raw,
                start=match.start(),
                end=end,
                pages=_page_for(text, refs, start, end),
                values=number_values(match.group("value")),
            )
        )

    return sorted(claims, key=lambda c: c.start)


def _quote(quote: str, start: int, end: int, text: str, refs: list[re.Match]) -> Claim:
    segments = tuple(s for s in ELLIPSIS.split(quote) if words_of(s))
    return Claim(
        kind="quote",
        text=quote,
        start=start,
        end=end,
        pages=_page_for(text, refs, start, end),
        segments=segments or (quote,),
    )
