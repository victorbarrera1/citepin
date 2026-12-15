"""Command line: ``citepin check``, ``citepin ask`` and ``citepin mcp``."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__, pdftext, report
from .annotate import annotate, default_target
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
    if args.format == "json":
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
