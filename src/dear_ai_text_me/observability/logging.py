# ==============================================================================
# || NAME     : observability/logging.py
# || FUNCTION : Centralised, structured (JSON) and non-blocking logging with
# ||            automatic secret redaction.
# ==============================================================================
"""Structured logging.

Design goals:

* **Zero impact on the hot path** - records are pushed to an in-memory queue;
  a background :class:`logging.handlers.QueueListener` thread serialises and
  writes them, so the event loop never blocks on I/O.
* **Machine-readable** - one JSON object per line (or plain text on request).
* **Safe** - every configured secret is masked in the final output, including
  tracebacks; noisy HTTP-client loggers that print request URLs (which contain
  the bot token) are raised to ``WARNING``.
* **Protocol-friendly** - output goes to ``stderr`` because ``stdout`` carries
  the MCP stdio protocol.

The library never configures logging on import (it only installs a
``NullHandler``). Applications call :func:`configure_logging` once.
"""

from __future__ import annotations

import atexit
import copy
import json
import logging
import queue
import sys
from datetime import UTC, datetime
from logging.handlers import QueueHandler, QueueListener
from typing import IO, TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..core.settings import Settings

__all__ = ["ROOT_LOGGER_NAME", "JsonFormatter", "configure_logging", "get_logger"]

ROOT_LOGGER_NAME = "dear_ai_text_me"
_NOISY_HTTP_LOGGERS = ("httpx", "httpx2", "httpcore", "httpcore2")
_STANDARD_RECORD_KEYS = frozenset(vars(logging.LogRecord("", 0, "", 0, "", None, None)))
_listener: QueueListener | None = None


# ******************************************************************************
# * LOGGER FACTORY
# * Namespaced loggers so applications can tune the library as a whole.
# ******************************************************************************
def get_logger(name: str) -> logging.Logger:
    """Return a logger below the library namespace.

    Args:
        name: Dotted suffix, e.g. ``"channels.telegram"``.

    Returns:
        The ``dear_ai_text_me.<name>`` logger.
    """
    return logging.getLogger(f"{ROOT_LOGGER_NAME}.{name}")


# ******************************************************************************
# * FORMATTERS
# * JSON serialisation plus a redaction pass over the final string.
# ******************************************************************************
class JsonFormatter(logging.Formatter):
    """Render a record as a single-line JSON object.

    Structured context passed via ``extra={...}`` is merged at the top level.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Serialise ``record`` to JSON.

        Args:
            record: The log record.

        Returns:
            A compact JSON document.
        """
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in vars(record).items():
            if key not in _STANDARD_RECORD_KEYS and not key.startswith("_"):
                payload[key] = value
        if record.exc_info and not record.exc_text:
            record.exc_text = self.formatException(record.exc_info)
        if record.exc_text:
            payload["traceback"] = record.exc_text
        return json.dumps(payload, default=str, ensure_ascii=False)


class _RedactingFormatter(logging.Formatter):
    """Delegate formatting, then mask every known secret in the output."""

    def __init__(self, inner: logging.Formatter, secrets: list[str]) -> None:
        super().__init__()
        self._inner = inner
        self._secrets = [s for s in secrets if s]

    def format(self, record: logging.LogRecord) -> str:
        text = self._inner.format(record)
        for secret in self._secrets:
            text = text.replace(secret, "***REDACTED***")
        return text


# ******************************************************************************
# * NON-BLOCKING HANDLER
# * Pre-renders message and traceback on the caller, defers I/O to a thread.
# ******************************************************************************
class _StructuredQueueHandler(QueueHandler):
    """Queue handler that keeps structured ``extra`` fields intact."""

    def prepare(self, record: logging.LogRecord) -> logging.LogRecord:
        prepared = copy.copy(record)
        prepared.msg = record.getMessage()
        prepared.args = None
        if record.exc_info:
            prepared.exc_text = logging.Formatter().formatException(record.exc_info)
            prepared.exc_info = None
        return prepared


# ******************************************************************************
# * CONFIGURATION ENTRY POINT
# * Idempotent: calling it again replaces the previous configuration.
# ******************************************************************************
def configure_logging(settings: Settings, *, stream: IO[str] | None = None) -> None:
    """Configure the library loggers from ``settings``.

    Args:
        settings: Provides ``log_level``, ``log_format`` and the secrets to mask.
        stream: Destination; defaults to ``sys.stderr``.
    """
    global _listener
    _stop_listener()

    inner: logging.Formatter = (
        JsonFormatter()
        if settings.log_format == "json"
        else logging.Formatter("%(asctime)s %(levelname)-8s %(name)s | %(message)s")
    )
    sink = logging.StreamHandler(stream or sys.stderr)
    sink.setFormatter(_RedactingFormatter(inner, settings.secrets()))

    log_queue: queue.SimpleQueue[logging.LogRecord] = queue.SimpleQueue()
    root = logging.getLogger(ROOT_LOGGER_NAME)
    root.handlers = [_StructuredQueueHandler(log_queue)]
    root.setLevel(settings.log_level)
    root.propagate = False

    for name in _NOISY_HTTP_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)

    _listener = QueueListener(log_queue, sink, respect_handler_level=False)
    _listener.start()


def _stop_listener() -> None:
    """Flush and stop the background writer, if any."""
    global _listener
    if _listener is not None:
        _listener.stop()
        _listener = None


atexit.register(_stop_listener)
