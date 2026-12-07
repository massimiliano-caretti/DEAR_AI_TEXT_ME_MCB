# ==============================================================================
# || NAME     : core/__init__.py
# || FUNCTION : Public surface of the core layer: settings, errors and models.
# ==============================================================================
"""Core layer: configuration, error contract and value objects."""

from .errors import (
    AttachmentError,
    ChannelError,
    ConfigurationError,
    DearAIError,
    ErrorCode,
    InvalidInputError,
    MessageDeliveryError,
    ReplyTimeoutError,
)
from .models import Attachment, IncomingMessage
from .settings import ENV_PREFIX, Settings, redact

__all__ = [
    "ENV_PREFIX",
    "Attachment",
    "AttachmentError",
    "ChannelError",
    "ConfigurationError",
    "DearAIError",
    "ErrorCode",
    "IncomingMessage",
    "InvalidInputError",
    "MessageDeliveryError",
    "ReplyTimeoutError",
    "Settings",
    "redact",
]
