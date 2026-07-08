# Contributing

Thank you for your interest in improving **DEAR_AI_TEXT_ME_MCB**! This guide
keeps contributions smooth and consistent.

## Getting started

```bash
git clone https://github.com/your-username/DEAR_AI_TEXT_ME_MCB.git
cd DEAR_AI_TEXT_ME_MCB
python -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install ".[dev]"
```

## Before opening a pull request

Please make sure the full local check passes:

```bash
pytest            # tests must pass (they need no network)
ruff check .      # no lint errors
mypy src          # no new type errors
```

## Coding conventions

- **Language:** all code, comments, docstrings, and identifiers are in English.
- **Style:** enforced by `ruff` (line length 88). Run `ruff format .` if desired.
- **Modularity:** keep each module focused and separate concerns with clear
  section headers, as in the existing files.
- **Docstrings:** every public function, class, and module has a docstring
  explaining *what* it does and *why*.
- **No secrets:** never commit credentials. Configuration comes from the
  environment or a git-ignored `.env` file.

## Adding a new messaging backend

Implement the abstract methods of
[`Channel`](src/dear_ai_text_me/channels/base.py), add unit tests that use an
in-memory fake (see [`tests/`](tests/) for the pattern), and document it in the
README. Do not add a heavy dependency without discussing it first in an issue.

## Reporting bugs & requesting features

Open an issue with a clear title, the steps to reproduce (for bugs), and what
you expected to happen. Minimal reproducible examples are hugely appreciated.

## License

By contributing, you agree that your contributions are licensed under the
project's [MIT License](LICENSE).
