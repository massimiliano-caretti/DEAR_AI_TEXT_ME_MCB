# ==============================================================================
# || NAME     : gui/settings.py
# || FUNCTION : GUI-only configuration (DEAR_AI_GUI_* variables), kept apart
# ||            from the library settings so the GUI stays fully optional.
# ==============================================================================
"""GUI settings.

Read from the same ``.env`` file as the library (single configuration file),
under the ``DEAR_AI_GUI_`` prefix. The library never reads these values.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ["GuiSettings"]


# ******************************************************************************
# * GUI SETTINGS
# ******************************************************************************
class GuiSettings(BaseSettings):
    """Web GUI configuration (env prefix ``DEAR_AI_GUI_``).

    Attributes:
        host: Bind address. Keep ``127.0.0.1``: the GUI has no login.
        port: Bind port.
        allowed_hosts: Host headers accepted (DNS-rebinding protection).
        max_upload_mb: Largest accepted upload, in megabytes.
        sse_keepalive_s: Seconds between keep-alive comments on the event stream.
        ask_max_timeout_s: Upper bound for the "Ask" timeout chosen in the UI.
        open_browser: Open the GUI in the default browser at start-up.
    """

    model_config = SettingsConfigDict(
        env_prefix="DEAR_AI_GUI_", env_file=".env", extra="ignore", frozen=True
    )

    host: str = "127.0.0.1"
    port: int = Field(default=8780, ge=1, le=65535)
    allowed_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1", "localhost"])
    max_upload_mb: int = Field(default=50, ge=1, le=2000)
    sse_keepalive_s: float = Field(default=15.0, gt=0)
    ask_max_timeout_s: float = Field(default=3600.0, gt=0)
    open_browser: bool = False
