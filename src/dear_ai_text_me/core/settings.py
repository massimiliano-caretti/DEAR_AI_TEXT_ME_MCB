# ==============================================================================
# || NAME     : core/settings.py
# || FUNCTION : Single source of truth for every tunable value. Reads
# ||            environment variables (prefix DEAR_AI_) and an optional .env.
# ==============================================================================
"""Centralised configuration.

Nothing in the library hard-codes a tunable value: every timeout, limit, path
and switch is a field of :class:`Settings`. Values are resolved in this order
(highest priority first):

1. keyword arguments passed to ``Settings(...)``;
2. environment variables named ``DEAR_AI_<FIELD>`` (e.g. ``DEAR_AI_MAX_RETRIES``);
3. the ``.env`` file in the current working directory;
4. the defaults declared below.

Secrets use :class:`pydantic.SecretStr`, so they never appear in ``repr`` or
logs. Credentials are optional *at load time* so that the MCP server and the GUI
can start and report a clear configuration error instead of crashing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

__all__ = ["ENV_PREFIX", "Settings", "redact"]

ENV_PREFIX = "DEAR_AI_"

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


# ******************************************************************************
# * SECRET REDACTION
# * Masks a secret so it can be displayed without leaking it.
# ******************************************************************************
def redact(secret: str | None, *, visible: int = 4) -> str:
    """Return a masked version of ``secret`` that is safe to display.

    Args:
        secret: The value to mask. ``None`` and ``""`` yield ``""``.
        visible: How many trailing characters stay readable.

    Returns:
        The masked string, e.g. ``"*****6789"`` for ``"123456789"``.
    """
    if not secret:
        return ""
    if len(secret) <= visible * 2:
        return "*" * len(secret)
    return "*" * (len(secret) - visible) + secret[-visible:]


def _split_list(value: Any) -> Any:
    """Turn a comma-separated environment string into a list of stripped items."""
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


# ******************************************************************************
# * SETTINGS MODEL
# * Grouped fields: backend, network, inbound, attachments, features, logging,
# * MCP server. Each field documents its environment variable.
# ******************************************************************************
class Settings(BaseSettings):
    """Validated runtime configuration (env prefix ``DEAR_AI_``).

    Attributes:
        channel: Registered backend name (``telegram``, ``memory``, or custom).
        telegram_token: Bot token issued by @BotFather (secret).
        telegram_chat_id: Numeric chat id or ``@username`` of the target chat.
        telegram_api_url: Base URL of the Telegram Bot API.
        request_timeout: Seconds allowed for one HTTP request (excl. long poll).
        max_retries: Retries for transient failures before giving up.
        retry_backoff_base: First backoff delay in seconds (doubles each retry).
        retry_backoff_max: Upper bound for one backoff delay, in seconds.
        max_retry_after: Longest server-imposed rate-limit wait honoured.
        long_poll_timeout: Seconds the backend may hold an inbound poll open.
        min_poll_delay: Minimum seconds between two empty polls (anti busy-loop).
        skip_backlog: Ignore messages queued before the first inbound poll.
        inbox_queue_size: Per-subscriber buffer; the oldest message is dropped
            when it overflows.
        max_consecutive_poll_failures: Transient poll failures tolerated before
            subscribers are notified and the poller stops.
        ask_timeout: Default seconds ``ask`` waits for a human reply.
        allowed_attachment_dirs: If non-empty, attachment paths must live under
            one of these directories (comma-separated in the environment).
        features: Feature names to enable (comma-separated); empty means all.
        log_level: Minimum level emitted by the library loggers.
        log_format: ``json`` (one object per line) or ``text``.
        mcp_server_name: Name advertised by the MCP server.
        mcp_transport: ``stdio``, ``streamable-http`` or ``sse``.
        mcp_host: Bind address for the HTTP transports.
        mcp_port: Bind port for the HTTP transports.
        memory_echo: Make the in-memory backend echo every sent text back.
    """

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        validate_default=True,
    )

    # --- Backend -------------------------------------------------------------
    channel: str = "telegram"
    telegram_token: SecretStr | None = None
    telegram_chat_id: str | None = None
    telegram_api_url: str = "https://api.telegram.org"

    # --- Network resilience --------------------------------------------------
    request_timeout: float = Field(default=30.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=10)
    retry_backoff_base: float = Field(default=0.5, ge=0)
    retry_backoff_max: float = Field(default=5.0, ge=0)
    max_retry_after: float = Field(default=30.0, ge=0)

    # --- Inbound messages ----------------------------------------------------
    long_poll_timeout: int = Field(default=25, ge=0, le=50)
    min_poll_delay: float = Field(default=1.0, ge=0)
    skip_backlog: bool = True
    inbox_queue_size: int = Field(default=1000, ge=1)
    max_consecutive_poll_failures: int = Field(default=5, ge=1)
    ask_timeout: float = Field(default=300.0, gt=0)

    # --- Attachments ---------------------------------------------------------
    allowed_attachment_dirs: Annotated[list[Path], NoDecode] = Field(default_factory=list)

    # --- Feature switches ----------------------------------------------------
    features: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # --- Observability -------------------------------------------------------
    log_level: LogLevel = "INFO"
    log_format: Literal["json", "text"] = "json"

    # --- MCP server ----------------------------------------------------------
    mcp_server_name: str = "dear-ai-text-me"
    mcp_transport: Literal["stdio", "streamable-http", "sse"] = "stdio"
    mcp_host: str = "127.0.0.1"
    mcp_port: int = Field(default=8765, ge=1, le=65535)

    # --- In-memory backend ---------------------------------------------------
    memory_echo: bool = False

    # ******************************************************************************
    # * NORMALISATION
    # * Accept friendly inputs (ints, blanks, comma lists) and normalise them.
    # ******************************************************************************
    @field_validator("telegram_chat_id", mode="before")
    @classmethod
    def _normalise_chat_id(cls, value: Any) -> str | None:
        """Accept ints, strip whitespace and treat blanks as missing."""
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @field_validator("telegram_token", mode="before")
    @classmethod
    def _normalise_token(cls, value: Any) -> Any:
        """Strip whitespace and treat a blank token as missing."""
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("telegram_api_url")
    @classmethod
    def _normalise_api_url(cls, value: str) -> str:
        """Require an http(s) URL and drop any trailing slash."""
        value = value.strip().rstrip("/")
        if not value.startswith(("http://", "https://")):
            raise ValueError("telegram_api_url must start with http:// or https://")
        return value

    @field_validator("features", mode="before")
    @classmethod
    def _parse_features(cls, value: Any) -> Any:
        """Parse ``"send_text, ask"`` into ``["send_text", "ask"]``."""
        return _split_list(value)

    @field_validator("allowed_attachment_dirs", mode="before")
    @classmethod
    def _parse_dirs(cls, value: Any) -> Any:
        """Parse a comma-separated list of directories."""
        return _split_list(value)

    @field_validator("allowed_attachment_dirs")
    @classmethod
    def _resolve_dirs(cls, value: list[Path]) -> list[Path]:
        """Resolve directories to absolute, symlink-free paths."""
        return [path.expanduser().resolve() for path in value]

    # ******************************************************************************
    # * SAFE VIEWS
    # * Helpers that expose configuration without ever leaking secrets.
    # ******************************************************************************
    @property
    def token_value(self) -> str:
        """Return the raw token, or ``""`` when not configured."""
        return self.telegram_token.get_secret_value() if self.telegram_token else ""

    def secrets(self) -> list[str]:
        """Return every secret value, for log redaction."""
        return [s for s in (self.token_value,) if s]

    def public_view(self) -> dict[str, Any]:
        """Return a JSON-serialisable view with secrets masked.

        Returns:
            Every field, with the token replaced by its redacted form
            (``None`` when no token is configured).
        """
        data = self.model_dump(mode="json")
        data["telegram_token"] = redact(self.token_value) if self.token_value else None
        return data
