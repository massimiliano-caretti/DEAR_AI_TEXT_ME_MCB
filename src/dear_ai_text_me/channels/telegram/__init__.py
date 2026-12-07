# ==============================================================================
# || NAME     : channels/telegram/__init__.py
# || FUNCTION : Public surface of the Telegram backend.
# ==============================================================================
"""Telegram backend (Bot API over HTTPS)."""

from .channel import TelegramChannel

__all__ = ["TelegramChannel"]
