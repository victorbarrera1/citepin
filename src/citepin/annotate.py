"""Write a copy of the PDF with every checked claim highlighted."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Highlight, Text
from pypdf.generic import ArrayObject, FloatObject, NameObject, TextStringObject

from .verify import CLOSE, NOT_FOUND, VERIFIED, WRONG_PAGE, Report, Result

COLORS = {VERIFIED: "8be28b", CLOSE: "ffd166", WRONG_PAGE: "7ec8ff"}
LABELS = {
    VERIFIED: "verified",
    CLOSE: "close, but not word for word",
    WRONG_PAGE: "found, but not on the page the answer cites",
    NOT_FOUND: "not found in this PDF",
}


def _note(result: Result) -> str:
    claim = result.claim
    lines = [f"citepin: {LABELS[result.verdict]}", f"Answer: {claim.text}"]
    if claim.pages:
        lines.append(f"Answer cites: {claim.cited}")
    for said, pdf in result.diff[:3]:
        lines.append(f"Answer says '{said or '(nothing)'}', PDF says '{pdf or '(nothing)'}'")
    return "\n".join(lines)


def annotate(source: str | Path, report: Report, target: str | Path) -> int:
    """Save ``target``: ``source`` plus one highlight per located claim.

    Claims that were not found get a sticky note at the top of page 1.
    Returns the number of annotations written.
    """
    reader = PdfReader(str(source))
    writer = PdfWriter(clone_from=reader)
    written = 0

    for result in report.results:
        if result.verdict not in COLORS:
            continue
        for rect in result.rects:
            box = writer.pages[rect.page - 1].mediabox
            height = float(box.top) - float(box.bottom)
            left = float(box.left) + rect.x0
            right = float(box.left) + rect.x1
            low = float(box.bottom) + height - rect.bottom
            high = float(box.bottom) + height - rect.top
            quads = ArrayObject(FloatObject(v) for v in (left, high, right, high, left, low, right, low))
            annotation = Highlight(
                rect=(left, low, right, high),
                quad_points=quads,
                highlight_color=COLORS[result.verdict],
                printing=True,
            )
            annotation[NameObject("/Contents")] = TextStringObject(_note(result))
            annotation[NameObject("/T")] = TextStringObject("citepin")
            writer.add_annotation(page_number=rect.page - 1, annotation=annotation)
            written += 1

    missing = [r for r in report.results if r.verdict == NOT_FOUND]
    if missing and writer.pages:
        box = writer.pages[0].mediabox
        lines = [f"citepin: {len(missing)} claim(s) from the answer are not in this PDF:"]
        lines += [f"- {r.claim.text}" + (f" ({r.claim.cited})" if r.claim.pages else "") for r in missing]
        x, y = float(box.left) + 8, float(box.top) - 28
        note = Text(rect=(x, y, x + 20, y + 20), text="\n".join(lines), open=False)
        writer.add_annotation(page_number=0, annotation=note)
        written += 1

    with open(target, "wb") as handle:
        writer.write(handle)
    return written


def default_target(source: str | Path) -> Path:
    path = Path(source)
    return path.with_name(f"{path.stem}.citepin.pdf")
