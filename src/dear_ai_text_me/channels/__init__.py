# ==============================================================================
# || NAME     : channels/__init__.py
# || FUNCTION : Public surface of the backend layer: contract, backends and
# ||            the name-based registry.
# ==============================================================================
"""Messaging backends."""

from .base import Channel
from .memory import MemoryChannel
from .registry import available_channels, build_channel, register_channel
from .telegram import TelegramChannel

__all__ = [
    "Channel",
    "MemoryChannel",
    "TelegramChannel",
    "available_channels",
    "build_channel",
    "register_channel",
]
