# ==============================================================================
# || NAME     : channels/telegram/transport.py
# || FUNCTION : Async HTTP transport for the Telegram Bot API: retry policy,
# ||            response validation, error mapping and token-safe errors.
# ==============================================================================
"""Telegram Bot API transport.

Retry policy (the reason this module exists):

* **Connection never established** (``ConnectError``/``ConnectTimeout``/
  ``PoolTimeout``): always retried - the request cannot have been processed.
* **Failure after the request was sent** (read timeout, dropped connection):
  retried only for idempotent methods (``getUpdates``, ``getMe``). Retrying a
  ``sendMessage`` here could deliver the message twice.
* **HTTP 429**: retried for every method after Telegram's ``retry_after``,
  provided it does not exceed ``settings.max_retry_after``.
* **HTTP 5xx**: retried only for idempotent methods.

Error messages never contain the request URL, which embeds the bot token;
exceptions are raised ``from None`` so the original (URL-bearing) exception is
not chained into tracebacks.
"""

from __future__ import annotations

from typing import Any

import anyio
import httpx2

from ...core.errors import ChannelError, DearAIError, ErrorCode, MessageDeliveryError
from ...core.settings import Settings
from ...observability.logging import get_logger

__all__ = ["TelegramTransport"]

_logger = get_logger("channels.telegram.transport")
_NOT_SENT_ERRORS = (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.PoolTimeout)


# ******************************************************************************
# * TRANSPORT
# * One AsyncClient per channel; ``call`` applies the retry policy.
# ******************************************************************************
class TelegramTransport:
    """Perform Bot API calls with retries and structured errors."""

    def __init__(self, settings: Settings, *, client: httpx2.AsyncClient | None = None) -> None:
        """Create the transport.

        Args:
            settings: Supplies the token, API URL, timeouts and retry policy.
            client: Optional pre-built client (tests, shared pools). When
                omitted, a private client is created and owned.
        """
        self._settings = settings
        self._token = settings.token_value
        self._client = client or httpx2.AsyncClient()
        self._owns_client = client is None

    async def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        files: dict[str, tuple[str, bytes, str]] | None = None,
        idempotent: bool,
        long_poll: float = 0.0,
    ) -> Any:
        """Invoke a Bot API method and return its ``result`` field.

        Args:
            method: Bot API method name, e.g. ``"sendMessage"``.
            params: Method parameters (JSON body, or form fields with files).
            files: Multipart uploads as ``{field: (filename, bytes, mime)}``.
            idempotent: Whether repeating the call cannot duplicate an effect.
            long_poll: Extra seconds the server may hold the request open.

        Returns:
            The decoded ``result`` value.

        Raises:
            ChannelError: Network failure, unavailable or malformed backend.
            MessageDeliveryError: Telegram refused the request.
        """
        timeout = httpx2.Timeout(self._settings.request_timeout + long_poll)
        attempts = self._settings.max_retries + 1
        for attempt in range(attempts):
            last_attempt = attempt == attempts - 1
            try:
                response = await self._post(method, params, files, timeout)
                return _parse_response(method, response)
            except httpx2.TransportError as exc:
                error = self._network_error(method, exc, idempotent)
                if last_attempt or not error.retryable:
                    raise error from None
                delay = self._backoff(attempt)
            except DearAIError as error:
                retry_delay = self._retry_delay(error, idempotent)
                if last_attempt or retry_delay is None:
                    raise
                delay = retry_delay
            _logger.warning(
                "Retrying Telegram %s in %.2fs (attempt %d/%d)",
                method,
                delay,
                attempt + 2,
                attempts,
                extra={"event": "telegram.retry", "method": method, "delay_s": delay},
            )
            await anyio.sleep(delay)
        raise AssertionError("unreachable")  # pragma: no cover

    async def aclose(self) -> None:
        """Close the HTTP client if this transport created it."""
        if self._owns_client:
            await self._client.aclose()

    # ******************************************************************************
    # * HTTP AND RETRY HELPERS
    # * Request building, error classification and backoff computation.
    # ******************************************************************************
    async def _post(
        self,
        method: str,
        params: dict[str, Any] | None,
        files: dict[str, tuple[str, bytes, str]] | None,
        timeout: httpx2.Timeout,
    ) -> httpx2.Response:
        url = f"{self._settings.telegram_api_url}/bot{self._token}/{method}"
        if files:
            form = {key: str(value) for key, value in (params or {}).items()}
            return await self._client.post(url, data=form, files=files, timeout=timeout)
        return await self._client.post(url, json=params or {}, timeout=timeout)

    def _network_error(
        self, method: str, exc: httpx2.TransportError, idempotent: bool
    ) -> ChannelError:
        """Build a token-free error and decide whether a retry is safe."""
        not_sent = isinstance(exc, _NOT_SENT_ERRORS)
        detail = (str(exc) or type(exc).__name__).replace(self._token, "***")
        message = f"Network error while calling Telegram '{method}': {detail}."
        if not not_sent and not idempotent:
            message += " The request may or may not have been delivered; it was not retried."
        return ChannelError(
            message,
            code=ErrorCode.NETWORK,
            details={"method": method, "cause": type(exc).__name__},
            retryable=not_sent or idempotent,
        )

    def _retry_delay(self, error: DearAIError, idempotent: bool) -> float | None:
        """Return how long to wait before retrying ``error``, or ``None``."""
        if error.code is ErrorCode.RATE_LIMITED:
            wait = float(error.details.get("retry_after", self._settings.retry_backoff_base))
            return wait if wait <= self._settings.max_retry_after else None
        if error.code is ErrorCode.BACKEND_UNAVAILABLE and idempotent:
            return self._settings.retry_backoff_base
        return None

    def _backoff(self, attempt: int) -> float:
        """Exponential backoff bounded by ``retry_backoff_max``."""
        return float(
            min(self._settings.retry_backoff_base * 2**attempt, self._settings.retry_backoff_max)
        )


# ******************************************************************************
# * RESPONSE VALIDATION AND ERROR MAPPING
# * Turns every Telegram outcome into either a result or a structured error.
# ******************************************************************************
_HINTS: dict[ErrorCode, str] = {
    ErrorCode.AUTH_FAILED: "Check DEAR_AI_TELEGRAM_TOKEN, or issue a new token with @BotFather.",
    ErrorCode.CHAT_NOT_FOUND: (
        "Open the bot in Telegram, press Start, then check DEAR_AI_TELEGRAM_CHAT_ID."
    ),
    ErrorCode.FORBIDDEN: (
        "The user blocked the bot, never started it, or the bot is not in the group."
    ),
    ErrorCode.POLLING_CONFLICT: (
        "Another process is reading this bot's updates, or a webhook is set "
        "(remove it with the deleteWebhook method)."
    ),
}


def _parse_response(method: str, response: httpx2.Response) -> Any:
    """Validate a Bot API envelope and return ``result`` or raise."""
    server_error = response.status_code >= 500
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        raise ChannelError(
            f"Telegram '{method}' returned an unexpected body (HTTP {response.status_code}).",
            code=ErrorCode.BACKEND_UNAVAILABLE if server_error else ErrorCode.BACKEND_PROTOCOL,
            details={"method": method, "status": response.status_code},
            retryable=server_error,
        )
    if payload.get("ok") is True:
        return payload.get("result")
    raise _api_error(method, payload, response.status_code)


def _api_error(method: str, payload: dict[str, Any], status: int) -> DearAIError:
    """Map an ``ok: false`` envelope to a precise structured error."""
    raw_code = payload.get("error_code")
    error_code = raw_code if isinstance(raw_code, int) else status
    description = str(payload.get("description") or "unknown error")
    raw_parameters = payload.get("parameters")
    parameters: dict[str, Any] = raw_parameters if isinstance(raw_parameters, dict) else {}
    details: dict[str, Any] = {"method": method, "telegram_error_code": error_code}

    if error_code >= 500:
        return ChannelError(
            f"Telegram is temporarily unavailable ({error_code}): {description}",
            code=ErrorCode.BACKEND_UNAVAILABLE,
            details=details,
            retryable=True,
        )
    code = {
        401: ErrorCode.AUTH_FAILED,
        403: ErrorCode.FORBIDDEN,
        409: ErrorCode.POLLING_CONFLICT,
    }.get(error_code, ErrorCode.BACKEND_REJECTED)
    retryable = False
    if error_code == 429:
        code, retryable = ErrorCode.RATE_LIMITED, True
        details["retry_after"] = parameters.get("retry_after", 1)
    elif "chat not found" in description.lower():
        code = ErrorCode.CHAT_NOT_FOUND
    if "migrate_to_chat_id" in parameters:
        details["migrate_to_chat_id"] = parameters["migrate_to_chat_id"]
        details["hint"] = "The group became a supergroup: update DEAR_AI_TELEGRAM_CHAT_ID."
    if code in _HINTS:
        details["hint"] = _HINTS[code]
    return MessageDeliveryError(
        f"Telegram '{method}' was rejected ({error_code}): {description}",
        code=code,
        details=details,
        retryable=retryable,
    )
