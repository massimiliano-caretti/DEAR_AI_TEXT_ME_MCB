# ==============================================================================
# || NAME     : features/runtime.py
# || FUNCTION : Shared state for MCP features: settings plus one lazily-built,
# ||            reference-counted AsyncMessenger.
# ==============================================================================
"""Feature runtime.

The messenger is created on first use, not at server start: a missing token
therefore surfaces as a structured ``CONFIGURATION`` tool error instead of a
server crash, and fixing ``.env`` takes effect at the next call. Sessions are
reference-counted so concurrent HTTP clients share one messenger, which is
closed when the last session ends.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable

from ..core.settings import Settings
from ..messenger.async_messenger import AsyncMessenger

__all__ = ["Runtime"]

MessengerFactory = Callable[[Settings], AsyncMessenger]


# ******************************************************************************
# * RUNTIME
# * Lazy creation, session reference counting and orderly shutdown.
# ******************************************************************************
class Runtime:
    """State shared by every registered feature."""

    def __init__(self, settings: Settings, factory: MessengerFactory | None = None) -> None:
        """Create the runtime.

        Args:
            settings: Active configuration.
            factory: Builds the messenger; defaults to
                :meth:`AsyncMessenger.from_settings`.
        """
        self.settings = settings
        self.enabled_features: list[str] = []
        self._factory = factory or AsyncMessenger.from_settings
        self._messenger: AsyncMessenger | None = None
        self._lock = asyncio.Lock()
        self._sessions = 0

    async def messenger(self) -> AsyncMessenger:
        """Return the shared messenger, creating it on first use.

        Raises:
            ConfigurationError: If the backend is not configured.
        """
        async with self._lock:
            if self._messenger is None:
                self._messenger = self._factory(self.settings)
            return self._messenger

    @contextlib.asynccontextmanager
    async def session(self) -> AsyncIterator[Runtime]:
        """Track one MCP session; close the messenger after the last one."""
        self._sessions += 1
        try:
            yield self
        finally:
            self._sessions -= 1
            if self._sessions == 0:
                await self.aclose()

    async def aclose(self) -> None:
        """Close the messenger; a later call to :meth:`messenger` rebuilds it."""
        async with self._lock:
            messenger, self._messenger = self._messenger, None
        if messenger is not None:
            await messenger.aclose()
