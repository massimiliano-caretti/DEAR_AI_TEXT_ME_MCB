"""Telegram backend built directly on the public Telegram Bot API.

This module talks to the official Telegram Bot HTTP API
(https://core.telegram.org/bots/api) using the ``requests`` library. It does
**not** wrap or vendor any third-party Telegram SDK; every request is
constructed here from scratch, which keeps the dependency surface small and the
behaviour transparent.

Only the handful of API methods this library needs are implemented:

* ``sendMessage``  -> :meth:`TelegramChannel.send_text`
* ``sendPhoto``    -> :meth:`TelegramChannel.send_image`
* ``sendDocument`` -> :meth:`TelegramChannel.send_document`
* ``getUpdates``   -> :meth:`TelegramChannel.poll_updates` / :meth:`flush_pending`

.. note::
   "Telegram" is a trademark of Telegram Messenger Inc. This project is not
   affiliated with, endorsed by, or sponsored by Telegram.
"""

from __future__ import annotations

import time
from typing import Any

try:
    import requests
except ImportError as exc:  # pragma: no cover - exercised only without the dep
    raise ImportError(
        "The 'requests' package is required to use the Telegram backend. "
        "Install it with:  pip install requests"
    ) from exc

from ..attachments import AttachmentSource, open_attachment
from ..config import TelegramConfig
from ..exceptions import ChannelError, MessageDeliveryError
from .base import Channel, IncomingMessage

__all__ = ["TelegramChannel"]

# Telegram rejects text messages longer than this many UTF-16 code units. We
# split on this boundary so long logs never fail to send.
_TELEGRAM_MESSAGE_LIMIT = 4096


# =============================================================================
# Telegram channel
# =============================================================================
class TelegramChannel(Channel):
    """A :class:`~dear_ai_text_me.channels.base.Channel` backed by Telegram."""

    def __init__(
        self,
        config: TelegramConfig,
        *,
        session: requests.Session | None = None,
    ) -> None:
        """Create a channel from a validated :class:`TelegramConfig`.

        Parameters
        ----------
        config:
            The validated Telegram configuration.
        session:
            An optional pre-built :class:`requests.Session`. Mainly useful for
            testing or for sharing connection pools; when omitted a private
            session is created and owned by this channel.
        """
        self._config = config
        self._session = session or requests.Session()
        self._owns_session = session is None
        # Cursor for getUpdates: the id of the next update we want to receive.
        self._next_offset: int | None = None

    # ------------------------------------------------------------------ #
    # Convenience constructor
    # ------------------------------------------------------------------ #
    @classmethod
    def from_credentials(
        cls,
        token: str,
        chat_id: str,
        **config_kwargs: Any,
    ) -> TelegramChannel:
        """Build a channel directly from a token and chat id."""
        return cls(TelegramConfig(token=token, chat_id=chat_id, **config_kwargs))

    # ------------------------------------------------------------------ #
    # Outbound methods
    # ------------------------------------------------------------------ #
    def send_text(self, text: str) -> int:
        """Send ``text``, transparently splitting it if it exceeds the API limit.

        Returns the message id of the **last** chunk sent.
        """
        if text is None:
            raise ValueError("text must not be None.")

        chunks = _split_text(str(text), _TELEGRAM_MESSAGE_LIMIT)
        last_message_id = -1
        for chunk in chunks:
            result = self._call(
                "sendMessage",
                data={"chat_id": self._config.chat_id, "text": chunk},
            )
            last_message_id = int(result.get("message_id", last_message_id))
        return last_message_id

    def send_image(
        self,
        image: AttachmentSource,
        caption: str | None = None,
        *,
        filename: str | None = None,
    ) -> int:
        """Send an image via ``sendPhoto`` (shown inline in the chat)."""
        data = {"chat_id": self._config.chat_id}
        if caption:
            data["caption"] = caption
        with open_attachment(image, filename) as (name, stream):
            result = self._call(
                "sendPhoto", data=data, files={"photo": (name, stream)}
            )
        return int(result.get("message_id", -1))

    def send_document(
        self,
        document: AttachmentSource,
        caption: str | None = None,
        *,
        filename: str | None = None,
    ) -> int:
        """Send any file via ``sendDocument`` (delivered as a download)."""
        data = {"chat_id": self._config.chat_id}
        if caption:
            data["caption"] = caption
        with open_attachment(document, filename) as (name, stream):
            result = self._call(
                "sendDocument", data=data, files={"document": (name, stream)}
            )
        return int(result.get("message_id", -1))

    # ------------------------------------------------------------------ #
    # Inbound methods
    # ------------------------------------------------------------------ #
    def poll_updates(self, long_poll_timeout: float = 0.0) -> list[IncomingMessage]:
        """Fetch new updates and return them as :class:`IncomingMessage` objects.

        Only text messages coming from the configured ``chat_id`` are returned;
        anything else (edits, other chats, non-text content) is ignored but
        still acknowledged so the cursor advances past it.
        """
        params: dict[str, Any] = {
            # ``timeout`` here is the Telegram-side long-poll duration.
            "timeout": int(long_poll_timeout),
            "allowed_updates": '["message"]',
        }
        if self._next_offset is not None:
            params["offset"] = self._next_offset

        # The HTTP read timeout must outlast the server-side long poll.
        http_timeout = self._config.request_timeout + long_poll_timeout
        updates = self._call("getUpdates", data=params, http_timeout=http_timeout)

        messages: list[IncomingMessage] = []
        for update in updates:
            update_id = update.get("update_id")
            if update_id is not None:
                self._next_offset = int(update_id) + 1

            message = _extract_text_message(update, self._config.chat_id)
            if message is not None:
                messages.append(message)
        return messages

    def flush_pending(self) -> None:
        """Fast-forward the cursor past every currently-queued update."""
        updates = self._call(
            "getUpdates",
            data={"timeout": 0, "allowed_updates": '["message"]'},
        )
        for update in updates:
            update_id = update.get("update_id")
            if update_id is not None:
                self._next_offset = int(update_id) + 1

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def close(self) -> None:
        """Close the underlying HTTP session if this channel created it."""
        if self._owns_session:
            self._session.close()

    # ------------------------------------------------------------------ #
    # Low-level HTTP plumbing (private)
    # ------------------------------------------------------------------ #
    def _endpoint(self, method: str) -> str:
        base = self._config.api_base_url.rstrip("/")
        return f"{base}/bot{self._config.token}/{method}"

    def _call(
        self,
        method: str,
        *,
        data: dict | None = None,
        files: dict | None = None,
        http_timeout: float | None = None,
    ) -> Any:
        """Perform an API call with retries and uniform error handling.

        Returns the ``result`` field of the Telegram JSON envelope. Network
        errors are retried up to ``config.max_retries`` times with a short
        backoff; API-level rejections are raised immediately as
        :class:`MessageDeliveryError`.
        """
        url = self._endpoint(method)
        timeout = http_timeout or self._config.request_timeout
        last_error: Exception | None = None

        for attempt in range(self._config.max_retries + 1):
            try:
                response = self._session.post(
                    url, data=data, files=files, timeout=timeout
                )
            except requests.RequestException as exc:  # transient network failure
                last_error = exc
                if attempt < self._config.max_retries:
                    time.sleep(_backoff_seconds(attempt))
                    continue
                raise ChannelError(
                    f"Network error while calling Telegram '{method}'."
                ) from exc

            return self._parse_response(method, response)

        # Unreachable in practice, but keeps type checkers satisfied.
        raise ChannelError(
            f"Telegram '{method}' failed after retries."
        ) from last_error

    def _parse_response(self, method: str, response: requests.Response) -> Any:
        """Validate a Telegram JSON envelope and return its ``result``."""
        try:
            payload = response.json()
        except ValueError as exc:
            raise ChannelError(
                f"Telegram '{method}' returned a non-JSON response "
                f"(HTTP {response.status_code})."
            ) from exc

        if payload.get("ok"):
            return payload.get("result")

        # ``ok`` is false: Telegram describes the problem in these fields.
        description = payload.get("description", "unknown error")
        error_code = payload.get("error_code", response.status_code)
        raise MessageDeliveryError(
            f"Telegram '{method}' was rejected (code {error_code}): {description}"
        )


# =============================================================================
# Module-level helpers (pure functions, easy to unit-test)
# =============================================================================
def _split_text(text: str, limit: int) -> list[str]:
    """Split ``text`` into chunks no longer than ``limit`` characters.

    Splitting prefers newline boundaries to keep log lines intact; when a single
    line is longer than ``limit`` it is hard-split. An empty string yields a
    single empty chunk so that an explicit blank message is still sent.
    """
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            # A single very long line: hard-split it.
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]
        if len(current) + len(line) > limit:
            chunks.append(current)
            current = line
        else:
            current += line
    if current:
        chunks.append(current)
    return chunks


def _extract_text_message(
    update: dict, expected_chat_id: str
) -> IncomingMessage | None:
    """Convert a raw Telegram update into an :class:`IncomingMessage`.

    Returns ``None`` when the update is not a text message from the expected
    chat, so callers can silently skip irrelevant updates.
    """
    message = update.get("message")
    if not isinstance(message, dict):
        return None

    text = message.get("text")
    if not isinstance(text, str):
        return None

    chat = message.get("chat", {})
    chat_id = str(chat.get("id", ""))
    # Security: only trust replies coming from the configured chat.
    if str(expected_chat_id) not in {chat_id, chat.get("username", "")}:
        return None

    sender_info = message.get("from", {}) or {}
    sender = sender_info.get("username") or sender_info.get("first_name")

    return IncomingMessage(
        message_id=int(message.get("message_id", -1)),
        chat_id=chat_id,
        text=text,
        sender=sender,
        timestamp=message.get("date"),
        raw=update,
    )


def _backoff_seconds(attempt: int) -> float:
    """Return a short, bounded exponential backoff delay for ``attempt``."""
    return min(2.0 ** attempt * 0.5, 5.0)
