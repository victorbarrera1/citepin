"""A Model Context Protocol server (stdio), so an agent can check its own quotes before answering.

Tools:

* ``search_pdf``: passages that match a query, with their pages, to quote from.
* ``find_quote``: where a piece of text is in the PDF, exactly or approximately.
* ``check_answer``: the full citepin check of a draft answer.

Run it with ``citepin mcp``. No dependencies beyond citepin itself.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

from . import __version__, pdftext, report
from .match import locate
from .retrieve import search
from .verify import check

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = (
    "Before you quote a PDF to the user, call search_pdf to get passages with page numbers, "
    'quote them word for word as "text" (p. N), then call check_answer on your draft and fix '
    "every quote that is not verified."
)

TOOLS = [
    {
        "name": "search_pdf",
        "description": "Find the passages of a PDF that best match a query. Returns each passage with "
        "its page number, so you can quote it word for word.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string", "description": "Path to the PDF file"},
                "query": {"type": "string"},
                "k": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
            },
            "required": ["pdf_path", "query"],
        },
    },
    {
        "name": "find_quote",
        "description": "Check whether a piece of text appears in a PDF. Returns the page, a score "
        "from 0 to 1 (1 = word for word) and the PDF's own wording.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string"},
                "text": {"type": "string"},
            },
            "required": ["pdf_path", "text"],
        },
    },
    {
        "name": "check_answer",
        "description": "Check every quote (text in double quotes, with an optional page like (p. 3)) "
        "and every number of a draft answer against the PDF. Verdicts: verified, close, wrong_page, "
        "not_found.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string"},
                "answer": {"type": "string"},
                "numbers": {"type": "boolean", "default": True},
            },
            "required": ["pdf_path", "answer"],
        },
    },
]


class ToolError(Exception):
    pass


def _document(path: str) -> pdftext.Document:
    file = Path(path).expanduser()
    if not file.is_file():
        raise ToolError(f"PDF not found: {path}")
    try:
        doc = pdftext.load(file)
    except Exception as exc:
        raise ToolError(f"could not read {file.name}: {exc}") from exc
    if not doc.compact:
        raise ToolError(f"{file.name} has no text layer; it needs OCR first")
    return doc


def search_pdf(args: dict) -> tuple[str, dict]:
    doc = _document(args["pdf_path"])
    found = search(doc, args["query"], k=int(args.get("k", 5)))
    data = {"passages": [{"page": p.page, "text": p.text, "score": p.score} for p in found]}
    text = "\n\n".join(f"[p. {p.page}] {p.text}" for p in found) or "No passage matched the query."
    return text, data


def find_quote(args: dict) -> tuple[str, dict]:
    doc = _document(args["pdf_path"])
    hit = locate(doc, args["text"])
    if hit is None or hit.score < 0.5:
        return "Not found in the PDF.", {"found": False}
    pages = doc.pages_of(hit.start, hit.end)
    wording = doc.printed(hit.start, hit.end)
    data = {"found": True, "exact": hit.exact, "score": hit.score, "pages": pages, "pdf_text": wording}
    kind = "Exact match" if hit.exact else f"Approximate match ({round(hit.score * 100)}%)"
    return f'{kind} on p. {", ".join(map(str, pages))}: "{wording}"', data


def check_answer(args: dict) -> tuple[str, dict]:
    doc = _document(args["pdf_path"])
    result = check(doc, args["answer"], numbers=bool(args.get("numbers", True)))
    return report.markdown(result), result.to_dict()


HANDLERS: dict[str, Callable[[dict], tuple[str, dict]]] = {
    "search_pdf": search_pdf,
    "find_quote": find_quote,
    "check_answer": check_answer,
}


def handle(message: dict) -> dict | None:
    """Answer one JSON-RPC message; notifications get no answer."""
    method = message.get("method")
    ident = message.get("id")
    if ident is None:
        return None
    params = message.get("params") or {}

    def ok(result: Any) -> dict:
        return {"jsonrpc": "2.0", "id": ident, "result": result}

    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
        return ok(
            {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "citepin", "version": __version__},
                "instructions": INSTRUCTIONS,
            }
        )
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        handler = HANDLERS.get(name)
        if handler is None:
            return {
                "jsonrpc": "2.0",
                "id": ident,
                "error": {"code": -32602, "message": f"unknown tool {name}"},
            }
        try:
            text, data = handler(params.get("arguments") or {})
        except (ToolError, KeyError, ValueError, TypeError) as exc:
            detail = f"missing argument {exc}" if isinstance(exc, KeyError) else str(exc)
            return ok({"content": [{"type": "text", "text": detail}], "isError": True})
        return ok({"content": [{"type": "text", "text": text}], "structuredContent": data, "isError": False})
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"unknown method {method}"}}


def serve(stdin: IO[str] | None = None, stdout: IO[str] | None = None) -> None:
    """Read one JSON-RPC message per line and write one answer per line."""
    source = stdin or sys.stdin
    sink = stdout or sys.stdout
    for line in source:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            answer: dict | None = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "parse error"},
            }
        else:
            answer = handle(message) if isinstance(message, dict) else None
        if answer is not None:
            sink.write(json.dumps(answer, ensure_ascii=False) + "\n")
            sink.flush()
