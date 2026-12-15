"""Show a Report as terminal text, Markdown or JSON."""

from __future__ import annotations

import json
from pathlib import Path

from .verify import CLOSE, NOT_FOUND, VERIFIED, WRONG_PAGE, Report, Result

SYMBOLS = {VERIFIED: "✓", CLOSE: "≈", WRONG_PAGE: "↷", NOT_FOUND: "✗"}
NAMES = {VERIFIED: "verified", CLOSE: "close", WRONG_PAGE: "wrong page", NOT_FOUND: "not found"}
COLORS = {VERIFIED: "32", CLOSE: "33", WRONG_PAGE: "36", NOT_FOUND: "31"}
WIDTH = 72


def _short(text: str, width: int = WIDTH) -> str:
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def _pages(pages: list[int]) -> str:
    if not pages:
        return ""
    shown = ",".join(str(p) for p in pages[:3]) + ("…" if len(pages) > 3 else "")
    return f"p.{shown}"


def _claim(result: Result) -> str:
    text = _short(result.claim.text)
    return f'"{text}"' if result.claim.kind == "quote" else text


def summary(report: Report) -> str:
    parts = [f"{report.count(v)} {NAMES[v]}" for v in (VERIFIED, CLOSE, WRONG_PAGE, NOT_FOUND)]
    return " · ".join(parts)


def text(report: Report, color: bool = False) -> str:
    def paint(code: str, value: str) -> str:
        return f"\033[{code}m{value}\033[0m" if color else value

    name = Path(report.pdf).name
    count = len(report.results)
    pages = f"{report.page_count} page" + ("" if report.page_count == 1 else "s")
    claims = f"{count} claim" + ("" if count == 1 else "s")
    lines = [paint("1", "citepin") + f"  {name} · {pages} · {claims}", ""]
    if not report.results:
        lines.append("  No quotes or numbers to check in this answer.")
    for result in report.results:
        verdict = result.verdict
        label = NAMES[verdict]
        if verdict == CLOSE:
            label = f"close {round(result.score * 100)}%"
        head = paint(COLORS[verdict], f"{SYMBOLS[verdict]} {label:<11}")
        line = f"  {head} {_pages(result.pages):<7} {_claim(result)}"
        if verdict == WRONG_PAGE:
            line += paint("90", f"  (answer cites {result.claim.cited})")
        lines.append(line)
        for said, pdf in result.diff[:3]:
            detail = f"answer: {said or '(nothing)'}   pdf: {pdf or '(nothing)'}"
            lines.append(" " * 24 + paint("90", _short(detail, 60)))
    lines += ["", "  " + summary(report)]
    return "\n".join(lines)


def markdown(report: Report) -> str:
    name = Path(report.pdf).name
    rows = [
        f"### citepin: `{name}`",
        "",
        f"{summary(report)}",
        "",
        "| | Claim | Cited | Found | Notes |",
        "|---|---|---|---|---|",
    ]
    for result in report.results:
        notes = "; ".join(f"answer `{a}` → PDF `{b}`" for a, b in result.diff[:3])
        if result.verdict == CLOSE:
            notes = f"{round(result.score * 100)}% match. " + notes
        claim = _claim(result).replace("|", "\\|")
        rows.append(
            f"| {SYMBOLS[result.verdict]} {NAMES[result.verdict]} | {claim} | "
            f"{result.claim.cited} | {_pages(result.pages)} | {notes} |"
        )
    return "\n".join(rows) + "\n"


def as_json(report: Report) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)
