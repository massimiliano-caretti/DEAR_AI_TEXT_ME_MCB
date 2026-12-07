# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
While the version is below 1.0.0, minor releases may contain breaking changes.

## [0.2.0] — 2026-12-07

A rewrite. The library is asynchronous at its core, exposes an MCP server and
ships an optional, separate web GUI.

### Added
- `AsyncMessenger`, the native asyncio API. `Messenger` is now a thin blocking
  wrapper that runs it on a private event-loop thread, so it also works in Jupyter.
- MCP server (`dear-ai-mcp`, extra `mcp`):
  - 6 tools: `send_text`, `send_image`, `send_file`, `ask_human`, `read_inbox`,
    `check_connection`
  - 3 resources: `dear-ai://status`, `dear-ai://config`, `dear-ai://features`
  - 3 prompts: `progress_update`, `request_approval`, `check_for_instructions`
  - transports: stdio, streamable-http and sse
  - features can be switched off one by one with `DEAR_AI_FEATURES`.
- Structured errors: `DearAIError` with a stable `ErrorCode`, a `retryable` flag
  and `details`. MCP tools return them as `{"error": {...}}` and never crash the server.
- Inbound hub: one poller shared by every consumer. Messages are broadcast to
  all subscribers and also kept in a bounded unread inbox. New methods
  `receive()` and `subscribe()`.
- Observability: structured JSON logs through a non-blocking queue, a latency
  record (`duration_ms`) for every operation and MCP tool, and secret redaction
  (tracebacks included).
- Centralised configuration (`Settings`, pydantic-settings) with `DEAR_AI_*`
  variables and a `.env` file.
- `MemoryChannel`, an offline backend for tests and demos (`DEAR_AI_CHANNEL=memory`).
- Backend registry (`register_channel`).
- Optional attachment allow-list (`DEAR_AI_ALLOWED_ATTACHMENT_DIRS`).
- Telegram: channel posts, `@channelname` targets (case-insensitive), caption
  and upload size checks, and hints for common errors (401, 403, 409, migrated groups).
- Optional web GUI in `gui/`, outside the package: live conversation over
  server-sent events, message / ask / image / file composer, status, latency
  and redacted configuration panels. Protected with a Host allow-list and a CSRF header.
- 181 offline tests: unit, integration and GUI. `mypy --strict` and `ruff` are clean.

### Changed
- **Breaking:** requires Python ≥ 3.11 (previously 3.9).
- **Breaking:** the HTTP client is `httpx2` (previously `requests`); `.env`
  loading is built in, so the `dotenv` extra was removed.
- **Breaking:** `Channel` is an async interface. `poll_updates(timeout)`,
  `send_image(attachment, caption)` and `send_document(attachment, caption)`
  take a loaded `Attachment`.
- **Breaking:** `listen()` takes `timeout=` (seconds of inactivity), not `poll_interval=`.
- Telegram length limits are counted in UTF-16 code units, as Telegram counts
  them; long text is split on line boundaries.
- The examples were rewritten and renumbered in learning order.

### Fixed
- The bot token could appear in exception messages and tracebacks.
- Retrying after a timeout could send the same message twice. Non-idempotent
  calls are now retried only when the request never left the machine.
- A retry could re-send an already consumed file stream.
- A busy loop when the long-poll timeout was 0.
- `@channelname` targets never matched incoming messages.
- Empty or whitespace-only texts were sent; length limits were counted in code points.
- A crash on non-JSON or non-object API responses (e.g. proxy error pages).
- Messages arriving during `ask()` were silently discarded.
- `flush_pending()` stopped after 100 pending updates.
- HTTP 429 (`retry_after`) and 5xx responses were not handled.
- Ctrl+C during the blocking `listen()` raised `RuntimeError` instead of
  `KeyboardInterrupt`.

## [0.1.0] — 2026-07-08

### Added
- Initial public release: `Messenger` facade, `send_text` / `send_image` /
  `send_file`, `ask()` and `listen()`, `TelegramChannel`, environment
  configuration, test suite and examples.
