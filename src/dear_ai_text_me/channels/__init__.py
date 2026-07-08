"""Messaging backends.

This subpackage groups the agnostic :class:`~.base.Channel` contract together
with its concrete implementations. Telegram is the only backend shipped today,
but the contract is designed so new backends (Slack, Discord, e-mail, custom
webhooks) can be added without touching the rest of the library.
"""

from __future__ import annotations

from .base import Channel, IncomingMessage
from .telegram import TelegramChannel

__all__ = ["Channel", "IncomingMessage", "TelegramChannel"]
