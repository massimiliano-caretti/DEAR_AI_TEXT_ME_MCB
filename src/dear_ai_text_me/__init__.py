"""dear_ai_text_me — an agnostic two-way messaging bridge for AI coding agents.

Give an AI assistant (Claude, Gemini, ChatGPT, ...) working inside your editor a
simple way to *text you*: progress updates, plots, and files — and to *listen*
for your replies and commands.

Quick start
-----------
>>> from dear_ai_text_me import Messenger
>>> bot = Messenger.from_env()          # reads DEAR_AI_TELEGRAM_* env vars
>>> bot.send_text("Training started ✅")
>>> answer = bot.ask("Continue to phase 2? (yes/no)")
>>> if answer and answer.lower().startswith("y"):
...     ...  # keep going

The public API is intentionally tiny. See :class:`Messenger` for everything you
need day to day; the ``channels`` subpackage is for extending the library to new
backends.
"""

from __future__ import annotations

from .channels.base import Channel, IncomingMessage
from .channels.telegram import TelegramChannel
from .client import Messenger
from .config import TelegramConfig
from .exceptions import (
    ChannelError,
    ConfigurationError,
    DearAIError,
    MessageDeliveryError,
    ReplyTimeoutError,
)

__version__ = "0.1.0"

__all__ = [
    # Facade
    "Messenger",
    # Configuration
    "TelegramConfig",
    # Channels
    "Channel",
    "IncomingMessage",
    "TelegramChannel",
    # Exceptions
    "DearAIError",
    "ConfigurationError",
    "ChannelError",
    "MessageDeliveryError",
    "ReplyTimeoutError",
    # Metadata
    "__version__",
]
