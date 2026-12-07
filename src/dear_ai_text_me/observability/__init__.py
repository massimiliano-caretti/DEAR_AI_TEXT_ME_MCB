# ==============================================================================
# || NAME     : observability/__init__.py
# || FUNCTION : Public surface of the observability layer (logging, tracing).
# ==============================================================================
"""Observability layer: structured logging and execution tracing."""

from .logging import ROOT_LOGGER_NAME, JsonFormatter, configure_logging, get_logger
from .tracing import traced

__all__ = ["ROOT_LOGGER_NAME", "JsonFormatter", "configure_logging", "get_logger", "traced"]
