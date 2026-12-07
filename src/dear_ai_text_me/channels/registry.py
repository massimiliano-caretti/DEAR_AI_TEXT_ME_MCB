# ==============================================================================
# || NAME     : channels/registry.py
# || FUNCTION : Maps backend names (settings.channel) to channel factories, so
# ||            new backends plug in without touching any other module.
# ==============================================================================
"""Backend registry.

>>> from dear_ai_text_me.channels.registry import register_channel
>>> register_channel("slack", SlackChannel.from_settings)   # doctest: +SKIP
"""

from __future__ import annotations

from collections.abc import Callable

from ..core.errors import ConfigurationError
from ..core.settings import ENV_PREFIX, Settings
from .base import Channel
from .memory import MemoryChannel
from .telegram import TelegramChannel

__all__ = ["ChannelFactory", "available_channels", "build_channel", "register_channel"]

ChannelFactory = Callable[[Settings], Channel]

_FACTORIES: dict[str, ChannelFactory] = {
    TelegramChannel.name: TelegramChannel.from_settings,
    MemoryChannel.name: MemoryChannel.from_settings,
}


# ******************************************************************************
# * REGISTRY API
# * Register, list and instantiate backends by name.
# ******************************************************************************
def register_channel(name: str, factory: ChannelFactory) -> None:
    """Register (or replace) a backend factory.

    Args:
        name: Value of ``DEAR_AI_CHANNEL`` that selects the backend.
        factory: Callable building the channel from :class:`Settings`.
    """
    _FACTORIES[name.strip().lower()] = factory


def available_channels() -> list[str]:
    """Return the registered backend names, sorted."""
    return sorted(_FACTORIES)


def build_channel(settings: Settings) -> Channel:
    """Instantiate the backend selected by ``settings.channel``.

    Args:
        settings: Runtime configuration.

    Returns:
        A ready-to-use channel.

    Raises:
        ConfigurationError: If the backend is unknown or misconfigured.
    """
    factory = _FACTORIES.get(settings.channel.strip().lower())
    if factory is None:
        raise ConfigurationError(
            f"Unknown channel {settings.channel!r} in {ENV_PREFIX}CHANNEL.",
            details={"available": available_channels()},
        )
    return factory(settings)
