# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] — 2026-07-08

### Added
- Initial public release.
- `Messenger` facade with `from_env` / `from_telegram` constructors.
- One-way messaging: `send_text` (`notify`), `send_image`, `send_file`.
- Two-way interaction: blocking `ask()` and streaming `listen()`.
- Agnostic `Channel` contract with a `TelegramChannel` reference backend built
  directly on the Telegram Bot API.
- Environment-based configuration with token redaction and optional `.env`
  support.
- Attachment normalisation for paths, raw bytes, and file objects.
- Test suite (no network required), examples, and full type hints.
