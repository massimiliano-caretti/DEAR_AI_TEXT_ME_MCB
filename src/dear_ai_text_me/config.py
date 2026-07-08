"""Configuration objects and helpers.

Secrets (bot tokens, chat identifiers) must **never** be hard-coded in source
files. This module centralises how configuration is expressed and loaded:

* :class:`TelegramConfig` is an immutable, validated container for the values a
  Telegram backend needs.
* :func:`redact` masks a secret so it can be shown in logs and error messages
  without leaking it.

Configuration can be supplied in three ways, in decreasing order of priority:

1. Explicit keyword arguments (``TelegramConfig(token=..., chat_id=...)``).
2. Environment variables (``TelegramConfig.from_env()``).
3. A ``.env`` file, loaded into the environment beforehand (see
   :func:`load_dotenv_if_available`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .exceptions import ConfigurationError

__all__ = [
    "DEFAULT_ENV_PREFIX",
    "TelegramConfig",
    "redact",
    "load_dotenv_if_available",
]

# Environment variables are namespaced with this prefix to avoid clashing with
# unrelated variables that may already exist in the user's shell.
DEFAULT_ENV_PREFIX = "DEAR_AI_"


# =============================================================================
# Secret handling
# =============================================================================
def redact(secret: str, *, visible: int = 4) -> str:
    """Return a masked version of ``secret`` that is safe to display.

    Only the last ``visible`` characters are kept; everything else becomes an
    asterisk. Empty strings are returned unchanged.

    >>> redact("123456789")
    '*****6789'
    """
    if not secret:
        return secret
    if len(secret) <= visible:
        return "*" * len(secret)
    return "*" * (len(secret) - visible) + secret[-visible:]


# =============================================================================
# Optional .env support
# =============================================================================
def load_dotenv_if_available(dotenv_path: str | None = None) -> bool:
    """Load a ``.env`` file into ``os.environ`` if ``python-dotenv`` is installed.

    This is a *soft* dependency: the library works without ``python-dotenv``.
    When the package is not installed, this function is a no-op and returns
    ``False`` instead of raising, so it is always safe to call.

    Parameters
    ----------
    dotenv_path:
        Optional explicit path to the ``.env`` file. When omitted,
        ``python-dotenv`` searches the current working directory and its
        parents.

    Returns
    -------
    bool
        ``True`` if a ``.env`` file was loaded, ``False`` otherwise.
    """
    try:
        from dotenv import load_dotenv  # type: ignore[import-not-found]
    except ImportError:
        return False
    return bool(load_dotenv(dotenv_path))


# =============================================================================
# Telegram configuration
# =============================================================================
@dataclass(frozen=True)
class TelegramConfig:
    """Immutable, validated configuration for the Telegram backend.

    Parameters
    ----------
    token:
        The bot token issued by Telegram's ``@BotFather``.
    chat_id:
        The identifier of the chat the messages are sent to. It can be a
        numeric user/group id or an ``@channelusername``.
    api_base_url:
        Base URL of the Telegram Bot API. Exposed for testing and for
        self-hosted API servers; defaults to the official endpoint.
    request_timeout:
        Default per-request timeout, in seconds, for short (non long-polling)
        HTTP calls.
    max_retries:
        How many times a failed HTTP request is retried before giving up.
    """

    token: str
    chat_id: str
    api_base_url: str = "https://api.telegram.org"
    request_timeout: float = 30.0
    max_retries: int = 2

    # Internal: keep validation errors readable by not exposing raw secrets.
    _redacted_token: str = field(init=False, repr=False, compare=False, default="")

    def __post_init__(self) -> None:
        # ``frozen=True`` forbids normal attribute assignment, so we go through
        # ``object.__setattr__`` to normalise and validate the values.
        object.__setattr__(self, "token", self.token.strip() if self.token else "")
        object.__setattr__(
            self, "chat_id", str(self.chat_id).strip() if self.chat_id else ""
        )
        object.__setattr__(self, "_redacted_token", redact(self.token))

        if not self.token:
            raise ConfigurationError(
                "Telegram bot token is missing. Obtain one from @BotFather and "
                f"provide it explicitly or via the {DEFAULT_ENV_PREFIX}TELEGRAM_TOKEN "
                "environment variable."
            )
        if not self.chat_id:
            raise ConfigurationError(
                "Telegram chat id is missing. Provide it explicitly or via the "
                f"{DEFAULT_ENV_PREFIX}TELEGRAM_CHAT_ID environment variable."
            )
        if self.request_timeout <= 0:
            raise ConfigurationError("request_timeout must be a positive number.")
        if self.max_retries < 0:
            raise ConfigurationError("max_retries cannot be negative.")

    # ------------------------------------------------------------------ #
    # Constructors
    # ------------------------------------------------------------------ #
    @classmethod
    def from_env(
        cls,
        prefix: str = DEFAULT_ENV_PREFIX,
        *,
        load_dotenv: bool = True,
    ) -> TelegramConfig:
        """Build a configuration from environment variables.

        The following variables are read (``<prefix>`` defaults to
        ``DEAR_AI_``)::

            <prefix>TELEGRAM_TOKEN      (required)
            <prefix>TELEGRAM_CHAT_ID    (required)
            <prefix>TELEGRAM_API_URL    (optional)
            <prefix>REQUEST_TIMEOUT     (optional, seconds)
            <prefix>MAX_RETRIES         (optional)

        Parameters
        ----------
        prefix:
            Namespace prepended to every variable name.
        load_dotenv:
            When ``True`` (default), attempt to load a ``.env`` file first via
            :func:`load_dotenv_if_available`.
        """
        if load_dotenv:
            load_dotenv_if_available()

        token = os.environ.get(f"{prefix}TELEGRAM_TOKEN", "")
        chat_id = os.environ.get(f"{prefix}TELEGRAM_CHAT_ID", "")
        api_base_url = os.environ.get(
            f"{prefix}TELEGRAM_API_URL", "https://api.telegram.org"
        )

        return cls(
            token=token,
            chat_id=chat_id,
            api_base_url=api_base_url,
            request_timeout=_float_from_env(
                f"{prefix}REQUEST_TIMEOUT", default=30.0
            ),
            max_retries=_int_from_env(f"{prefix}MAX_RETRIES", default=2),
        )

    # ------------------------------------------------------------------ #
    # Representation
    # ------------------------------------------------------------------ #
    def __repr__(self) -> str:  # pragma: no cover - trivial
        # Never expose the raw token in a repr; use the redacted form.
        return (
            f"TelegramConfig(token={self._redacted_token!r}, "
            f"chat_id={self.chat_id!r}, api_base_url={self.api_base_url!r})"
        )


# =============================================================================
# Small typed environment readers
# =============================================================================
def _float_from_env(name: str, *, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigurationError(
            f"Environment variable {name}={raw!r} is not a valid number."
        ) from exc


def _int_from_env(name: str, *, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigurationError(
            f"Environment variable {name}={raw!r} is not a valid integer."
        ) from exc
