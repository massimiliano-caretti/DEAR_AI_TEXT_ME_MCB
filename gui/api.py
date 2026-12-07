# ==============================================================================
# || NAME     : gui/api.py
# || FUNCTION : JSON and server-sent-events endpoints that expose every library
# ||            operation to the browser (status, send, ask, live inbox).
# ==============================================================================
"""HTTP API of the optional web GUI.

Every endpoint delegates to the public library API. Library errors become
``{"error": {...}}`` JSON bodies with a meaningful HTTP status, so the browser
shows the same structured error an MCP client would receive.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any

from starlette.datastructures import UploadFile
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from dear_ai_text_me import AsyncMessenger, DearAIError, ErrorCode, InvalidInputError, __version__

from .settings import GuiSettings

__all__ = ["MessengerHolder", "build_routes", "error_response"]

_STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.INVALID_INPUT: 400,
    ErrorCode.ATTACHMENT_UNREADABLE: 400,
    ErrorCode.ATTACHMENT_NOT_FOUND: 404,
    ErrorCode.ATTACHMENT_FORBIDDEN: 403,
    ErrorCode.CONFIGURATION: 503,
    ErrorCode.REPLY_TIMEOUT: 408,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.INTERNAL: 500,
}


# ******************************************************************************
# * MESSENGER HOLDER
# * Lazily builds the messenger so a missing token is a visible state, not a
# * start-up crash; a fixed .env is picked up on the next request.
# ******************************************************************************
class MessengerHolder:
    """Own one lazily-created :class:`AsyncMessenger`."""

    def __init__(self, factory: Callable[[], AsyncMessenger]) -> None:
        """Store the factory.

        Args:
            factory: Builds the messenger (raises ``ConfigurationError`` when
                credentials are missing).
        """
        self._factory = factory
        self._messenger: AsyncMessenger | None = None
        self._lock = asyncio.Lock()

    async def get(self) -> AsyncMessenger:
        """Return the messenger, creating it on first use."""
        async with self._lock:
            if self._messenger is None:
                self._messenger = self._factory()
            return self._messenger

    async def aclose(self) -> None:
        """Close the messenger if it was created."""
        if self._messenger is not None:
            await self._messenger.aclose()
            self._messenger = None


# ******************************************************************************
# * ERROR MAPPING AND REQUEST PARSING
# ******************************************************************************
def error_response(error: DearAIError) -> JSONResponse:
    """Render a library error as an HTTP JSON response.

    Args:
        error: The structured error.

    Returns:
        ``{"error": envelope}`` with a status derived from the error code.
    """
    return JSONResponse(
        {"error": error.to_dict()}, status_code=_STATUS_BY_CODE.get(error.code, 502)
    )


async def _json_body(request: Request) -> dict[str, Any]:
    """Return the JSON object body or raise ``InvalidInputError``."""
    try:
        body = await request.json()
    except ValueError as exc:
        raise InvalidInputError("Request body must be valid JSON.") from exc
    if not isinstance(body, dict):
        raise InvalidInputError("Request body must be a JSON object.")
    return body


def _endpoint(
    handler: Callable[[Request], Awaitable[Response]],
) -> Callable[[Request], Awaitable[Response]]:
    """Convert library errors raised by ``handler`` into JSON responses."""

    async def wrapped(request: Request) -> Response:
        try:
            return await handler(request)
        except DearAIError as error:
            return error_response(error)

    return wrapped


# ******************************************************************************
# * ROUTES
# * status, send/text, send/image, send/file, ask, events (SSE).
# ******************************************************************************
def build_routes(holder: MessengerHolder, settings: GuiSettings) -> list[Route]:
    """Create the API routes.

    Args:
        holder: Provides the messenger.
        settings: GUI limits (upload size, keep-alive, ask timeout).

    Returns:
        Starlette routes mounted under ``/api``.
    """
    max_bytes = settings.max_upload_mb * 1024 * 1024

    async def status(request: Request) -> Response:
        payload: dict[str, Any] = {"version": __version__}
        try:
            messenger = await holder.get()
            payload.update(ok=True, **await messenger.status())
            payload["config"] = messenger.settings.public_view()
        except DearAIError as error:
            payload.update(ok=False, error=error.to_dict())
        return JSONResponse(payload)

    async def send_text(request: Request) -> Response:
        body = await _json_body(request)
        messenger = await holder.get()
        message_id = await messenger.send_text(body.get("text"))  # type: ignore[arg-type]
        return JSONResponse({"sent": True, "message_id": message_id})

    def upload(kind: str) -> Callable[[Request], Awaitable[Response]]:
        async def handler(request: Request) -> Response:
            async with request.form(max_part_size=max_bytes) as form:
                file = form.get("file")
                if not isinstance(file, UploadFile):
                    raise InvalidInputError("Attach a file in the 'file' form field.")
                data = await file.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise InvalidInputError(f"File exceeds {settings.max_upload_mb} MB.")
                caption = str(form.get("caption") or "").strip() or None
                messenger = await holder.get()
                send = messenger.send_image if kind == "image" else messenger.send_file
                message_id = await send(data, caption, filename=file.filename or None)
            return JSONResponse({"sent": True, "message_id": message_id})

        return handler

    async def ask(request: Request) -> Response:
        body = await _json_body(request)
        messenger = await holder.get()
        try:
            timeout = float(body.get("timeout", messenger.settings.ask_timeout))
        except (TypeError, ValueError) as exc:
            raise InvalidInputError("timeout must be a number of seconds.") from exc
        timeout = min(timeout, settings.ask_max_timeout_s)
        reply = await messenger.ask_message(body.get("question"), timeout=timeout)  # type: ignore[arg-type]
        return JSONResponse(
            {"answered": reply is not None, "reply": reply.to_dict() if reply else None}
        )

    async def events(request: Request) -> Response:
        return StreamingResponse(
            _event_stream(holder, settings.sse_keepalive_s),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return [
        Route("/api/status", _endpoint(status), methods=["GET"]),
        Route("/api/send/text", _endpoint(send_text), methods=["POST"]),
        Route("/api/send/image", _endpoint(upload("image")), methods=["POST"]),
        Route("/api/send/file", _endpoint(upload("file")), methods=["POST"]),
        Route("/api/ask", _endpoint(ask), methods=["POST"]),
        Route("/api/events", events, methods=["GET"]),
    ]


# ******************************************************************************
# * SERVER-SENT EVENTS
# * One subscription per browser tab; keep-alive comments; errors as events.
# ******************************************************************************
def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _event_stream(holder: MessengerHolder, keepalive: float) -> AsyncGenerator[str, None]:
    """Yield inbound messages as SSE frames until the client disconnects."""
    try:
        messenger = await holder.get()
        async with messenger.subscribe() as subscription:
            yield _sse("ready", {"ok": True})
            while True:
                message = await subscription.get(keepalive)
                yield ": keep-alive\n\n" if message is None else _sse("message", message.to_dict())
    except DearAIError as error:
        yield _sse("failure", error.to_dict())
    # A client disconnect cancels this generator; the ``async with`` above
    # then unsubscribes, which stops the poller when nobody else listens.
