# ==============================================================================
# || NAME     : observability/tracing.py
# || FUNCTION : Decorator that records latency and outcome of every public
# ||            async operation and MCP tool as structured log events.
# ==============================================================================
"""Lightweight execution tracing.

``@traced("messenger.send_text")`` wraps a coroutine function and emits one
log record per call with ``event``, ``outcome`` (``ok``/``error``/``crash``/
``cancelled``), ``duration_ms`` and, on failure, ``error_code``. The record is
only built when the level is enabled, so disabled tracing costs a single
``isEnabledFor`` check.
"""

from __future__ import annotations

import asyncio
import functools
import logging
import time
from collections.abc import Callable, Coroutine
from typing import Any, ParamSpec, TypeVar

from ..core.errors import DearAIError
from .logging import get_logger

__all__ = ["traced"]

P = ParamSpec("P")
R = TypeVar("R")

_logger = get_logger("trace")


# ******************************************************************************
# * EVENT EMISSION
# * Builds the structured record only when the level is enabled.
# ******************************************************************************
def _emit(level: int, event: str, started: float, outcome: str, **fields: object) -> None:
    """Log one trace event if ``level`` is enabled."""
    if _logger.isEnabledFor(level):
        duration_ms = round((time.perf_counter() - started) * 1000, 3)
        _logger.log(
            level,
            "%s %s in %.1f ms",
            event,
            outcome,
            duration_ms,
            extra={"event": event, "outcome": outcome, "duration_ms": duration_ms, **fields},
            exc_info=outcome == "crash",
        )


# ******************************************************************************
# * DECORATOR
# * Wraps coroutine functions; preserves signature and docstring for MCP.
# ******************************************************************************
def traced(
    event: str,
) -> Callable[[Callable[P, Coroutine[Any, Any, R]]], Callable[P, Coroutine[Any, Any, R]]]:
    """Trace latency and outcome of a coroutine function.

    Args:
        event: Stable event name, e.g. ``"mcp.tool.send_text"``.

    Returns:
        A decorator preserving the wrapped function's metadata.
    """

    def decorate(func: Callable[P, Coroutine[Any, Any, R]]) -> Callable[P, Coroutine[Any, Any, R]]:
        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            started = time.perf_counter()
            try:
                result = await func(*args, **kwargs)
            except DearAIError as exc:
                _emit(logging.WARNING, event, started, "error", error_code=exc.code.value)
                raise
            except asyncio.CancelledError:
                _emit(logging.DEBUG, event, started, "cancelled")
                raise
            except Exception:
                _emit(logging.ERROR, event, started, "crash")
                raise
            _emit(logging.INFO, event, started, "ok")
            return result

        return wrapper

    return decorate
