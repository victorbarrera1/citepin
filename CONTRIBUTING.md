# Contributing to citepin

Thanks for helping! citepin is small on purpose: Python 3.10+, two runtime dependencies, no API keys, and verdicts you can explain line by line.

## Setup

```bash
git clone https://github.com/victorbarrera1/citepin && cd citepin
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

The test PDFs are generated on the fly with reportlab (a dev-only dependency), so no binary fixtures are needed except `examples/lease/lease.pdf`, which `examples/lease/make_pdf.py` rebuilds.

## Branches (git flow)

- `main` holds released versions only, each one tagged (`v0.1.0`, ...).
- `develop` is where the next version comes together.
- Work on `feature/<short-name>` branches created from `develop`, and open your PR against `develop`.
- Releases go through `release/<version>` and are merged into `main` and back into `develop`.
- Urgent fixes for a release go through `hotfix/<version>` from `main`.

## Commits

Small commits, one topic each, in the form `type(scope): description`, for example `fix(claims): read page refs like "S. 4"`. Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`.

## What makes a good PR

- A test for every behavior change, with the smallest PDF that shows it (see `tests/conftest.py`).
- No new runtime dependencies, and nothing that needs a network connection or an API key to run `check`.
- Keep verdicts deterministic: same PDF and same answer, same output.
- Update `CHANGELOG.md` under **Unreleased**.

## Reporting a wrong verdict

Wrong verdicts are the most valuable bug reports. Please include the answer text, the output of `citepin check FILE.pdf ANSWER --format json`, what you expected, and the PDF if you can share it (or a page that shows the problem).
