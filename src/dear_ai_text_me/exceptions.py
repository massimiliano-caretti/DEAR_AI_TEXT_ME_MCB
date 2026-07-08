"""Exception hierarchy for the ``dear_ai_text_me`` package.

All exceptions raised by this library derive from :class:`DearAIError`, so that
callers can catch every library-specific failure with a single ``except``
clause while still being able to react to more granular error types when they
need to.

The hierarchy is intentionally shallow and self-documenting:

    DearAIError
    ├── ConfigurationError      -> invalid / missing configuration
    ├── ChannelError            -> a messaging backend failed
    │   └── MessageDeliveryError-> an outgoing message could not be delivered
    └── ReplyTimeoutError       -> no human reply arrived within the deadline
"""

from __future__ import annotations

__all__ = [
    "DearAIError",
    "ConfigurationError",
    "ChannelError",
    "MessageDeliveryError",
    "ReplyTimeoutError",
]


# =============================================================================
# Base error
# =============================================================================
class DearAIError(Exception):
    """Base class for every error raised by ``dear_ai_text_me``."""


# =============================================================================
# Configuration
# =============================================================================
class ConfigurationError(DearAIError):
    """Raised when the library is configured with missing or invalid values.

    Typical causes: an empty bot token, a missing chat identifier, or an
    environment variable that could not be found.
    """


# =============================================================================
# Messaging backends
# =============================================================================
class ChannelError(DearAIError):
    """Raised when a messaging backend (a :class:`~.channels.base.Channel`) fails.

    This is the generic transport-level error. It usually wraps a lower-level
    exception (for example a network error) accessible through
    :pyattr:`Exception.__cause__`.
    """


class MessageDeliveryError(ChannelError):
    """Raised when an outgoing message is rejected by the messaging backend.

    Unlike a bare :class:`ChannelError`, this signals that the request reached
    the backend but was refused (for example: an invalid token, an unknown
    chat, or a payload that violates the backend's limits).
    """


# =============================================================================
# Two-way interaction
# =============================================================================
class ReplyTimeoutError(DearAIError):
    """Raised when no human reply is received before the configured timeout.

    Only raised by blocking helpers such as :meth:`~.client.Messenger.ask`
    when they are asked to fail loudly instead of returning ``None``.
    """
