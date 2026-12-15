"""Command line: ``citepin check``, ``citepin ask`` and ``citepin mcp``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__, pdftext, report
from .annotate import annotate, default_target
from .ask import ask
from .llm import LLMError, client
from .verify import VERDICTS, Report, check

EXIT_OK, EXIT_FAILED, EXIT_ERROR = 0, 1, 2


class CliError(Exception):
    """A problem with the input that the user can fix."""


def _utf8_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass


def _use_color(choice: str) -> bool:
    if choice == "always":
        return True
    if choice == "never" or os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return sys.stdout.isatty()


def _fail_on(value: str) -> tuple[str, ...]:
    if value.strip().lower() == "none":
        return ()
    names = tuple(v.strip().replace("-", "_") for v in value.split(",") if v.strip())
    unknown = [n for n in names if n not in VERDICTS]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"unknown verdict {', '.join(unknown)}; use {', '.join(VERDICTS)} or none"
        )
    return names


def load_pdf(path: str) -> pdftext.Document:
    file = Path(path)
    if not file.is_file():
        raise CliError(f"PDF not found: {path}")
    try:
        doc = pdftext.load(file)
    except Exception as exc:  # pdfminer raises many kinds of errors on broken files
        raise CliError(f"could not read {file.name} as a PDF: {exc}") from exc
    if not doc.compact:
        raise CliError(
            f"{file.name} has no text layer (it is probably scanned). "
            "Run OCR first, for example: ocrmypdf input.pdf output.pdf"
        )
    return doc


def read_answer(source: str | None) -> str:
    if source in (None, "-"):
        if sys.stdin is None or sys.stdin.isatty():
            raise CliError("give the answer as a file, or pipe it in: pbpaste | citepin check doc.pdf")
        data = sys.stdin.buffer.read()
        return data.decode("utf-8-sig", errors="replace")
    file = Path(source)
    if not file.is_file():
        raise CliError(f"answer file not found: {source}")
    return file.read_text(encoding="utf-8-sig", errors="replace")


def add_check_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--format", choices=("text", "markdown", "json"), default="text")
    parser.add_argument(
        "--highlight",
        nargs="?",
        const="",
        metavar="OUT.pdf",
        help="save a copy of the PDF with every claim highlighted (default: NAME.citepin.pdf)",
    )
    parser.add_argument(
        "--fail-on",
        type=_fail_on,
        default=("not_found",),
        metavar="VERDICTS",
        help="exit with 1 when any claim gets one of these verdicts (comma separated, "
        "default: not_found; e.g. not_found,wrong_page,close or none)",
    )
    parser.add_argument("--min-score", type=float, default=0.8, help="lowest score for 'close' (0-1)")
    parser.add_argument("--min-words", type=int, default=3, help="shortest quote to check, in words")
    parser.add_argument(
        "--page-offset",
        type=int,
        default=0,
        help="printed page number minus PDF page number (e.g. 100 if PDF page 1 is printed as 101)",
    )
    parser.add_argument("--no-numbers", action="store_true", help="only check quotes")
    parser.add_argument("--color", choices=("auto", "always", "never"), default="auto")


def emit(result: Report, args: argparse.Namespace, pdf_path: str) -> int:
    if args.format == "none":
        pass
    elif args.format == "json":
        print(report.as_json(result))
    elif args.format == "markdown":
        print(report.markdown(result), end="")
    else:
        print(report.text(result, color=_use_color(args.color)))
    if args.highlight is not None:
        target = Path(args.highlight) if args.highlight else default_target(pdf_path)
        annotate(pdf_path, result, target)
        print(f"highlighted copy: {target}", file=sys.stderr)
    return EXIT_FAILED if result.failed(args.fail_on) else EXIT_OK


def run_check(args: argparse.Namespace) -> int:
    doc = load_pdf(args.pdf)
    answer = read_answer(args.answer)
    result = check(
        doc,
        answer,
        min_words=args.min_words,
        min_score=args.min_score,
        page_offset=args.page_offset,
        numbers=not args.no_numbers,
    )
    return emit(result, args, args.pdf)


def run_ask(args: argparse.Namespace) -> int:
    doc = load_pdf(args.pdf)
    complete = client(args.model, args.base_url, timeout=args.timeout)
    try:
        answer = ask(
            doc,
            args.question,
            complete,
            k=args.k,
            repairs=args.repairs,
            min_score=args.min_score,
            numbers=not args.no_numbers,
        )
    except LLMError as exc:
        raise CliError(str(exc)) from exc
    if args.format == "json":
        print(json.dumps(answer.to_dict(), ensure_ascii=False, indent=2))
        args.format = "none"
    else:
        print(answer.text.strip())
        print()
        if answer.rounds > 1:
            print(f"(answer rewritten {answer.rounds - 1} time(s) because a quote was not in the PDF)")
            print()
    return emit(answer.report, args, args.pdf)


def run_mcp(args: argparse.Namespace) -> int:
    from .mcp import serve

    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass
    serve()
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="citepin",
        description="Check that every quote and number in an AI answer is really in the PDF.",
    )
    parser.add_argument("--version", action="version", version=f"citepin {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    check_parser = commands.add_parser(
        "check",
        help="check an answer (from any AI) against a PDF",
        description="Check the quotes and numbers of an answer against a PDF. "
        "Exit code 0 when nothing failed, 1 when a claim failed, 2 on errors.",
    )
    check_parser.add_argument("pdf", help="the PDF the answer is about")
    check_parser.add_argument("answer", nargs="?", help="file with the answer (default: stdin)")
    add_check_options(check_parser)
    check_parser.set_defaults(func=run_check)

    ask_parser = commands.add_parser(
        "ask",
        help="ask a local or hosted model about a PDF; every quote is checked before you see it",
        description="Answer a question about a PDF with a model that must quote the PDF. "
        "Quotes that are not in the PDF are sent back for one rewrite, then checked again. "
        "Uses Ollama on localhost by default (no API key); any OpenAI-compatible endpoint works.",
    )
    ask_parser.add_argument("pdf")
    ask_parser.add_argument("question")
    ask_parser.add_argument("--model", help="model name (env CITEPIN_MODEL, default llama3.1:8b)")
    ask_parser.add_argument(
        "--base-url",
        help="OpenAI-compatible base URL (env CITEPIN_BASE_URL, default http://localhost:11434/v1). "
        "The key, if any, comes from CITEPIN_API_KEY or OPENAI_API_KEY.",
    )
    ask_parser.add_argument("--k", type=int, default=5, help="passages to give the model")
    ask_parser.add_argument("--repairs", type=int, default=1, help="rewrites allowed when a quote fails")
    ask_parser.add_argument("--timeout", type=float, default=300)
    add_check_options(ask_parser)
    # the model was told to quote word for word, so a "close" quote is a failure too
    ask_parser.set_defaults(func=run_ask, page_offset=0, min_words=3, fail_on=("not_found", "close"))

    mcp_parser = commands.add_parser(
        "mcp",
        help="run an MCP server (stdio) so agents can check their own quotes",
        description="Serve the tools search_pdf, find_quote and check_answer over MCP (stdio).",
    )
    mcp_parser.set_defaults(func=run_mcp)
    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8_output()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except CliError as exc:
        print(f"citepin: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
