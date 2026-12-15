# citepin

**Your AI quoted the PDF. Did the PDF actually say that?**

citepin checks every quote and number in an AI answer against the PDF it is about, and tells you which ones are really there, on which page, and which ones the model made up. It works with answers from any chatbot (ChatGPT, Claude, NotebookLM, your own RAG app), runs offline, and gives the same verdict every time.

[![ci](https://github.com/victorbarrera1/citepin/actions/workflows/ci.yml/badge.svg)](https://github.com/victorbarrera1/citepin/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![no API keys](https://img.shields.io/badge/API%20keys-none-brightgreen)

![citepin checking a chatbot's summary of a lease and highlighting each claim in the PDF](docs/demo.gif)

```bash
pip install git+https://github.com/victorbarrera1/citepin
```

No API keys, no embeddings, no model downloads. Two small dependencies ([pdfplumber](https://github.com/jsvine/pdfplumber) and [pypdf](https://github.com/py-pdf/pypdf)), both permissively licensed.

## Why?

Chatbots are very good at sounding like they read the document. They put sentences in quotation marks, add `(p. 3)`, and still get the number, the page or the whole sentence wrong. Checking by hand means Ctrl+F for every quote, which nobody does.

Most "chat with your PDF" tools show citations, but a citation only says where the model *looked*, not that the words are there. One developer who built citation checks into a RAG demo found that the guard only confirmed the cited page had been retrieved, not that the quoted wording appeared on it ([source](https://dev.to/liujony/citations-are-a-test-not-a-feature-1e1c)). Document-extraction vendors make the same point: a value you cannot tie to a region of a page should never be accepted ([source](https://www.nutrient.io/blog/extraction-hallucination-detection/)).

citepin does exactly that, and only that, for answers you already have:

| The answer says | citepin says | Exit code fails? |
|---|---|---|
| a quote that is in the PDF, on the cited page | ✓ **verified**, with page and position | no |
| a quote with a word or number changed | ≈ **close** (score, and the exact difference: `answer: 30  pdf: 60`) | optional |
| a real quote with the wrong page | ↷ **wrong page** (where it really is) | optional |
| a quote or number that is nowhere in the PDF | ✗ **not found** | yes |

## Quick start

**1. Check an answer.** Save what the chatbot said to a file (or pipe it in) and point citepin at the PDF:

```bash
citepin check contract.pdf answer.md
pbpaste | citepin check contract.pdf          # or read the answer from stdin
```

It finds every passage in double quotes (`"…"`, `“…”`, `«…»`, Markdown `>` blockquotes) and every number outside them (two digits or more, or with a currency or percent sign), reads page references such as `(p. 3)`, `pp. 4-5`, `page 12`, `pág. 7` or `[p3]`, and checks each one.

**2. See where each claim really is.**

```bash
citepin check contract.pdf answer.md --highlight
```

writes `contract.citepin.pdf`, a copy of the PDF with verified quotes in green, close ones in amber and wrong-page ones in blue. Hover a highlight to see the verdict; a note on page 1 lists what was not found.

**3. Gate it in CI or a script.**

```bash
citepin check report.pdf summary.md --fail-on not_found,wrong_page,close --format json
```

Exit code `0` means every claim passed, `1` means at least one failed, `2` means citepin could not run (missing file, broken PDF, no text layer). `--format markdown` prints a table ready for a PR comment.

## Ask with a local model, verified

`citepin ask` answers a question about a PDF with a model that must quote it. Before you see the answer, every quote is checked. If one is not in the PDF, the model gets it back with the closest real text and one chance to fix it; whatever is still wrong is flagged.

```bash
ollama pull llama3.1:8b
citepin ask lease.pdf "How much notice do I need to give to leave early?"
```

It uses [Ollama](https://ollama.com) on `localhost` by default, so nothing leaves your machine. Any OpenAI-compatible endpoint works too:

```bash
export CITEPIN_BASE_URL=https://api.example.com/v1 CITEPIN_API_KEY=... CITEPIN_MODEL=some-model
citepin ask report.pdf "What was the 2025 revenue?" --k 8 --repairs 2
```

## Let your agent check itself (MCP)

`citepin mcp` runs a [Model Context Protocol](https://modelcontextprotocol.io) server over stdio with three tools:

- `search_pdf`: the passages that best match a query, with page numbers, so the agent can quote word for word.
- `find_quote`: whether a piece of text is in the PDF, with page, score and the PDF's own wording.
- `check_answer`: the full check of a draft answer, before the agent sends it.

Add it to any MCP client, for example Claude Desktop's `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "citepin": { "command": "citepin", "args": ["mcp"] }
  }
}
```

## Options

| Option | Default | What it does |
|---|---|---|
| `--format text\|markdown\|json` | `text` | Output for people, PR comments or scripts |
| `--highlight [OUT.pdf]` | off | Save a highlighted copy (`NAME.citepin.pdf` if no name) |
| `--fail-on VERDICTS` | `not_found` (`ask`: `not_found,close`) | Verdicts that make the exit code `1`; `none` never fails |
| `--min-score` | `0.8` | Lowest similarity (0 to 1) that still counts as **close** |
| `--min-words` | `3` | Shorter quoted text is ignored (so `"yes"` is not a claim) |
| `--page-offset N` | `0` | For PDFs whose printed page numbers differ from the PDF's (page 1 printed as 101: `--page-offset 100`) |
| `--no-numbers` | off | Check quotes only |
| `--color auto\|always\|never` | `auto` | Colors in the terminal |

`ask` also takes `--model`, `--base-url`, `--k` (passages given to the model), `--repairs` (rewrites allowed) and `--timeout`. Environment variables: `CITEPIN_MODEL`, `CITEPIN_BASE_URL`, `CITEPIN_API_KEY` (or `OPENAI_API_KEY`).

## How it works

1. **Read the PDF once.** pdfplumber gives every character with its box. citepin keeps the letters and digits (accents and case folded), joins words split by a hyphen at the end of a line, and remembers where each character sits on the page.
2. **Find the claims.** Quotes, their cited pages and numbers are pulled out of the answer. Ellipses (`…`) split a quote into parts that must all be found.
3. **Exact match first.** Punctuation, spacing, curly quotes and line breaks are ignored, so `"$1,850.00"` matches `$1,850.00` even when the PDF splits it across lines.
4. **Then fuzzy.** Rare words of the quote vote for candidate places; each candidate is scored with a word-level sequence match. That is how a changed number (`30` vs `60`) becomes **close 94%** with the exact difference, instead of a silent miss.
5. **Numbers** are compared as values, in both `1,234.56` and `1.234,56` styles. A percent in the answer must be a percent in the PDF.
6. **Highlight.** The matched characters become one highlight per line, written into a copy of the PDF with pypdf.

Everything is deterministic: same PDF and same answer, same verdicts.

## Limits

- **Scanned PDFs** have no text layer. Run them through OCR first, for example `ocrmypdf scan.pdf scan-ocr.pdf`.
- citepin checks that quoted **wording and numbers are in the document**. It does not judge whether a paraphrase without quotes is a fair summary, and a number found elsewhere in the PDF counts as present.
- Multi-column layouts and tables are read in pdfplumber's order; quotes that run across columns may score as **close**.
- Page numbers are PDF page numbers unless you pass `--page-offset`.

## Try the demo

```bash
git clone https://github.com/victorbarrera1/citepin && cd citepin
pip install -e .
cd examples/lease && ./demo.sh
```

[`examples/lease`](examples/lease) has a made-up three-page lease and a chatbot summary that looks right. Four of its seven claims have a problem.

## Contributing

Issues and PRs are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Wrong verdicts are the most useful bug reports.

## License

[MIT](LICENSE)
