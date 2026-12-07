# Contributing

Thank you for helping improve **DEAR_AI_TEXT_ME_MCB**. This page lists the
rules a change must follow to be merged.

## Set-up

```bash
git clone https://github.com/massimiliano-caretti/DEAR_AI_TEXT_ME_MCB.git
cd DEAR_AI_TEXT_ME_MCB
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Checks every pull request must pass

```bash
pytest                       # 181 offline tests: unit, integration, GUI
ruff check . && ruff format --check .
mypy --strict src gui
```

The tests never touch the network and never read your `.env`: a fixture clears
every `DEAR_AI_*` variable and runs each test in a temporary directory.

## Conventions

| Rule | Detail |
|---|---|
| Language | Code, comments, docstrings and documentation in English. |
| File header | Every file starts with a box that gives its `NAME` and `FUNCTION`. |
| Block separators | Logical blocks are framed with `# ****` lines that name and explain the block. |
| Docstrings | Google style (`Args:`, `Returns:`, `Raises:`), enforced by ruff `D`. |
| Configuration | No hard-coded values: add a field to `core/settings.py` (`DEAR_AI_*`) and document it in `.env.example`. |
| Errors | Raise a `DearAIError` subclass with an `ErrorCode`; never let an exception escape an MCP tool or a GUI endpoint. |
| Logging | Use `observability.get_logger`; time new operations with `@traced("area.name")`. Never log a secret. |
| Async | I/O is `async`; blocking calls are not allowed on the event loop (ruff `ASYNC`). |
| Isolation | The package never imports from `gui/`; the library and its tests must pass with `gui/` deleted. |

## Adding a messaging backend

1. Subclass `dear_ai_text_me.channels.Channel` and implement its async methods.
2. Register it with `register_channel("name", factory)` in `channels/registry.py`.
3. Add unit tests with an in-memory fake (see `tests/fakes/telegram_api.py`).

## Adding an MCP feature

1. Create `features/<name>.py` with a `register(server, runtime)` function and a
   `FEATURE = Feature(...)` declaration. Wrap every tool in `tool_guard`.
2. Add it to `ALL_FEATURES` in `features/registry.py`.
3. Add integration tests in `tests/integration/test_mcp_server.py`.

## Commits and licensing

Keep commits focused, with imperative messages (`fix(telegram): ...`). By
contributing you agree that your contribution is licensed under the project's
[MIT License](LICENSE). Do not add a dependency whose license is not
permissive (MIT, BSD, Apache-2.0, PSF, ISC) without discussing it first.
