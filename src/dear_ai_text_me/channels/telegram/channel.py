# ==============================================================================
# || NAME     : channels/telegram/channel.py
# || FUNCTION : Telegram implementation of the Channel contract, built directly
# ||            on the public Bot API (sendMessage, sendPhoto, sendDocument,
# ||            getUpdates, getMe).
# ==============================================================================
"""Telegram backend.

"Telegram" is a trademark of Telegram Messenger Inc. This project is not
affiliated with, endorsed by, or sponsored by Telegram.

The numeric limits below are facts of the Bot API protocol, not tunable
settings: https://core.telegram.org/bots/api
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx2

from ...core.errors import ChannelError, ConfigurationError, ErrorCode, InvalidInputError
from ...core.models import Attachment, IncomingMessage
from ...core.settings import ENV_PREFIX, Settings
from ...text.splitting import require_text, split_text, utf16_len
from ..base import Channel
from .parsing import ChatTarget, parse_update, update_id_of
from .transport import TelegramTransport

__all__ = ["TelegramChannel"]

# ******************************************************************************
# * PROTOCOL LIMITS
# * Published Bot API constraints (UTF-16 units for text, bytes for uploads).
# ******************************************************************************
MESSAGE_LIMIT = 4096
CAPTION_LIMIT = 1024
PHOTO_MAX_BYTES = 10 * 1024 * 1024
DOCUMENT_MAX_BYTES = 50 * 1024 * 1024
ALLOWED_UPDATES = ["message", "channel_post"]


# ******************************************************************************
# * TELEGRAM CHANNEL
# * Outbound sending, cursor-based inbound polling and introspection.
# ******************************************************************************
class TelegramChannel(Channel):
    """A :class:`~dear_ai_text_me.channels.base.Channel` backed by Telegram."""

    name = "telegram"

    def __init__(self, settings: Settings, *, client: httpx2.AsyncClient | None = None) -> None:
        """Create the channel.

        Args:
            settings: Must define ``telegram_token`` and ``telegram_chat_id``.
            client: Optional HTTP client (tests, connection sharing).

        Raises:
            ConfigurationError: If the token or chat id is missing.
        """
        if not settings.token_value:
            raise ConfigurationError(
                f"Telegram bot token is missing. Set {ENV_PREFIX}TELEGRAM_TOKEN "
                "(issued by @BotFather) in the environment or in .env.",
                details={"variable": f"{ENV_PREFIX}TELEGRAM_TOKEN"},
            )
        if not settings.telegram_chat_id:
            raise ConfigurationError(
                f"Telegram chat id is missing. Set {ENV_PREFIX}TELEGRAM_CHAT_ID "
                "in the environment or in .env.",
                details={"variable": f"{ENV_PREFIX}TELEGRAM_CHAT_ID"},
            )
        self._target = ChatTarget.parse(settings.telegram_chat_id)
        self._transport = TelegramTransport(settings, client=client)
        self._offset: int | None = None
        self._inbound_lock = asyncio.Lock()

    @classmethod
    def from_settings(cls, settings: Settings) -> TelegramChannel:
        """Build a channel from settings (registry factory hook)."""
        return cls(settings)

    # --- Outbound ------------------------------------------------------------
    async def send_text(self, text: str) -> int:
        """Send ``text``, split on UTF-16 boundaries (see base class)."""
        message_id = -1
        for chunk in split_text(require_text(text), MESSAGE_LIMIT):
            result = await self._transport.call(
                "sendMessage", {"chat_id": self._target.raw, "text": chunk}, idempotent=False
            )
            message_id = _message_id(result)
        return message_id

    async def send_image(self, attachment: Attachment, caption: str | None = None) -> int:
        """Send an image via ``sendPhoto`` (see base class)."""
        _check_size(attachment, PHOTO_MAX_BYTES, "image", "send it as a file instead")
        return await self._upload("sendPhoto", "photo", attachment, caption)

    async def send_document(self, attachment: Attachment, caption: str | None = None) -> int:
        """Send a file via ``sendDocument`` (see base class)."""
        _check_size(attachment, DOCUMENT_MAX_BYTES, "file", "compress or split it")
        return await self._upload("sendDocument", "document", attachment, caption)

    # --- Inbound -------------------------------------------------------------
    async def poll_updates(self, timeout: float) -> list[IncomingMessage]:
        """Long-poll ``getUpdates`` and advance the cursor (see base class)."""
        server_timeout = max(0, int(timeout))
        async with self._inbound_lock:
            params: dict[str, Any] = {"timeout": server_timeout, "allowed_updates": ALLOWED_UPDATES}
            if self._offset is not None:
                params["offset"] = self._offset
            updates = await self._fetch_updates(params, long_poll=server_timeout)
            messages: list[IncomingMessage] = []
            for update in updates:
                self._advance(update)
                message = parse_update(update, self._target)
                if message is not None:
                    messages.append(message)
            return messages

    async def flush_pending(self) -> None:
        """Skip the whole backlog using Telegram's ``offset=-1`` (see base class)."""
        async with self._inbound_lock:
            updates = await self._fetch_updates(
                {"offset": -1, "timeout": 0, "allowed_updates": ALLOWED_UPDATES}, long_poll=0
            )
            for update in updates:
                self._advance(update)

    # --- Introspection and lifecycle -----------------------------------------
    async def describe(self) -> dict[str, Any]:
        """Call ``getMe`` and describe the bot and target chat."""
        me = await self._transport.call("getMe", idempotent=True)
        bot = me if isinstance(me, dict) else {}
        return {
            "backend": self.name,
            "bot_id": bot.get("id"),
            "bot_username": bot.get("username"),
            "bot_name": bot.get("first_name"),
            "chat_id": self._target.raw,
        }

    async def aclose(self) -> None:
        """Close the HTTP transport."""
        await self._transport.aclose()

    # ******************************************************************************
    # * PRIVATE HELPERS
    # * Multipart uploads, cursor bookkeeping and result validation.
    # ******************************************************************************
    async def _upload(
        self, method: str, field: str, attachment: Attachment, caption: str | None
    ) -> int:
        params: dict[str, Any] = {"chat_id": self._target.raw}
        if caption is not None and caption.strip():
            if utf16_len(caption) > CAPTION_LIMIT:
                raise InvalidInputError(
                    f"Caption is longer than {CAPTION_LIMIT} characters; send the extra "
                    "text as a separate message.",
                    details={"limit": CAPTION_LIMIT, "length": utf16_len(caption)},
                )
            params["caption"] = caption
        files = {field: (attachment.filename, attachment.data, attachment.mime_type)}
        result = await self._transport.call(method, params, files=files, idempotent=False)
        return _message_id(result)

    async def _fetch_updates(self, params: dict[str, Any], *, long_poll: float) -> list[Any]:
        result = await self._transport.call(
            "getUpdates", params, idempotent=True, long_poll=long_poll
        )
        if not isinstance(result, list):
            raise ChannelError(
                "Telegram 'getUpdates' returned a non-list result.",
                code=ErrorCode.BACKEND_PROTOCOL,
            )
        return result

    def _advance(self, update: Any) -> None:
        update_id = update_id_of(update)
        if update_id is not None:
            self._offset = max(self._offset or 0, update_id + 1)


def _message_id(result: Any) -> int:
    """Extract ``message_id`` from a sent Message object."""
    if isinstance(result, dict) and isinstance(result.get("message_id"), int):
        return int(result["message_id"])
    raise ChannelError(
        "Telegram response does not contain a message_id.", code=ErrorCode.BACKEND_PROTOCOL
    )


def _check_size(attachment: Attachment, limit: int, kind: str, advice: str) -> None:
    """Reject uploads larger than the Bot API allows."""
    if attachment.size > limit:
        raise InvalidInputError(
            f"The {kind} is {attachment.size / 1_048_576:.1f} MB; Telegram accepts at most "
            f"{limit // 1_048_576} MB for this type ({advice}).",
            details={"size_bytes": attachment.size, "limit_bytes": limit},
        )
