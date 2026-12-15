# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-15

### Added

- `citepin check`: checks every quote (double quotes, guillemets, Markdown blockquotes) and number of an AI answer against a PDF, with the cited pages (`p. 3`, `pp. 4-5`, `page 12`, `pág. 7`, `[p3]`).
- Verdicts `verified`, `close` (with score and the exact words that differ), `wrong_page` and `not_found`.
- Exact matching that ignores punctuation, case, accents, ligatures and line-end hyphens; fuzzy matching by rare-word anchors and word-level sequence scores.
- Numbers compared as values in both `1,234.56` and `1.234,56` styles; a percent must be a percent in the PDF.
- `--highlight`: a copy of the PDF with every claim highlighted where it really is, and a note listing what was not found.
- Text, Markdown and JSON reports; exit codes for CI (`--fail-on`).
- `--page-offset` for PDFs whose printed page numbers differ from the PDF's.
- `citepin ask`: answers with a local Ollama model or any OpenAI-compatible endpoint, checks every quote and sends failed ones back once with the closest real text.
- `citepin mcp`: MCP server over stdio with `search_pdf`, `find_quote` and `check_answer`.
- Example in `examples/lease` and CI on Linux, macOS and Windows with Python 3.10 to 3.14.

[Unreleased]: https://github.com/victorbarrera1/citepin/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/victorbarrera1/citepin/releases/tag/v0.1.0
