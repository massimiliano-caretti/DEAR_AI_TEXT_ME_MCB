# ==============================================================================
# || NAME     : dear_ai_text_me/__init__.py
# || FUNCTION : Package root: version and the public library API.
# ==============================================================================
"""Two-way messaging bridge between programs (or AI agents) and a human.

Usable as an async/sync Python library and as an MCP server.

>>> from dear_ai_text_me import Messenger
>>> with Messenger.from_env() as bot:                    # doctest: +SKIP
...     bot.send_text("Training started")
...     answer = bot.ask("Continue to phase 2? (yes/no)", timeout=120)

The MCP server lives in :mod:`dear_ai_text_me.mcp_server` (``mcp`` extra) and
is not imported here, so the library works without MCP installed.
"""

import logging

__version__ = "0.2.0"

from .attachments import AttachmentSource, load_attachment
from .channels import (
    Channel,
    MemoryChannel,
    TelegramChannel,
    available_channels,
    build_channel,
    register_channel,
)
from .core import (
    Attachment,
    AttachmentError,
    ChannelError,
    ConfigurationError,
    DearAIError,
    ErrorCode,
    IncomingMessage,
    InvalidInputError,
    MessageDeliveryError,
    ReplyTimeoutError,
    Settings,
    redact,
)
from .messenger import AsyncMessenger, Messenger
from .observability import configure_logging

logging.getLogger(__name__).addHandler(logging.NullHandler())

__all__ = [
    "AsyncMessenger",
    "Attachment",
    "AttachmentError",
    "AttachmentSource",
    "Channel",
    "ChannelError",
    "ConfigurationError",
    "DearAIError",
    "ErrorCode",
    "IncomingMessage",
    "InvalidInputError",
    "MemoryChannel",
    "MessageDeliveryError",
    "Messenger",
    "ReplyTimeoutError",
    "Settings",
    "TelegramChannel",
    "__version__",
    "available_channels",
    "build_channel",
    "configure_logging",
    "load_attachment",
    "redact",
    "register_channel",
]
