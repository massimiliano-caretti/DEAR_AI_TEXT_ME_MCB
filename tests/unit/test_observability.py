# ==============================================================================
# || NAME     : tests/unit/test_observability.py
# || FUNCTION : Unit tests for JSON logging, secret redaction and tracing.
# ==============================================================================
"""Observability tests."""

from __future__ import annotations

import io
import json
import logging
from collections.abc import Iterator

import pytest

from dear_ai_text_me import InvalidInputError
from dear_ai_text_me.observability import configure_logging, get_logger, traced
from dear_ai_text_me.observability.logging import _stop_listener
from tests.conftest import make_settings
from tests.fakes.telegram_api import TOKEN


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    stream = io.StringIO()
    configure_logging(make_settings(log_level="DEBUG"), stream=stream)
    yield stream
    _stop_listener()
    logging.getLogger("dear_ai_text_me").handlers = []


def _records(stream: io.StringIO) -> list[dict[str, object]]:
    _stop_listener()  # flush the background writer
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_logs_are_json_with_extra_fields(log_stream: io.StringIO) -> None:
    get_logger("test").info("hello %s", "world", extra={"event": "unit", "n": 3})
    record = _records(log_stream)[0]
    assert record["message"] == "hello world"
    assert record["event"] == "unit" and record["n"] == 3
    assert record["level"] == "INFO" and record["logger"] == "dear_ai_text_me.test"


def test_secrets_are_redacted_everywhere(log_stream: io.StringIO) -> None:
    logger = get_logger("test")
    logger.warning("url https://api/bot%s/send", TOKEN)
    try:
        raise RuntimeError(f"boom {TOKEN}")
    except RuntimeError:
        logger.exception("failed")
    output = json.dumps(_records(log_stream))
    assert TOKEN not in output
    assert "***REDACTED***" in output


def test_text_format_is_supported() -> None:
    stream = io.StringIO()
    configure_logging(make_settings(log_format="text"), stream=stream)
    get_logger("test").info("plain")
    _stop_listener()
    assert "plain" in stream.getvalue() and not stream.getvalue().startswith("{")


def test_http_client_loggers_are_quietened(log_stream: io.StringIO) -> None:
    assert logging.getLogger("httpx2").level == logging.WARNING


async def test_traced_records_latency_and_outcomes(log_stream: io.StringIO) -> None:
    @traced("unit.ok")
    async def ok() -> int:
        return 1

    @traced("unit.error")
    async def error() -> None:
        raise InvalidInputError("bad")

    @traced("unit.crash")
    async def crash() -> None:
        raise RuntimeError("bug")

    assert await ok() == 1
    with pytest.raises(InvalidInputError):
        await error()
    with pytest.raises(RuntimeError):
        await crash()
    records = {r["event"]: r for r in _records(log_stream)}
    assert records["unit.ok"]["outcome"] == "ok"
    assert isinstance(records["unit.ok"]["duration_ms"], float)
    assert records["unit.error"]["error_code"] == "INVALID_INPUT"
    assert records["unit.crash"]["outcome"] == "crash" and "traceback" in records["unit.crash"]


async def test_traced_preserves_metadata() -> None:
    @traced("unit.meta")
    async def documented(x: int) -> int:
        """Doc."""
        return x

    assert documented.__name__ == "documented" and documented.__doc__ == "Doc."
