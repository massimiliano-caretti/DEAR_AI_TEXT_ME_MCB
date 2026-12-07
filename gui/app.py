# ==============================================================================
# || NAME     : gui/app.py
# || FUNCTION : Starlette application factory for the optional web GUI:
# ||            security middleware, API routes and static front-end.
# ==============================================================================
"""Web GUI application.

Isolation contract: this folder imports the library's public API; the library
never imports anything from here. Deleting ``gui/`` leaves the library, its
tests and the MCP server untouched.

Security: the GUI has no login, so it binds to localhost by default, rejects
unexpected ``Host`` headers (DNS rebinding) and requires a custom header on
every state-changing request (cross-site request forgery).
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator, Callable
from pathlib import Path

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from dear_ai_text_me import AsyncMessenger, Settings
from dear_ai_text_me.observability import get_logger

from .api import MessengerHolder, build_routes
from .settings import GuiSettings

__all__ = ["CSRF_HEADER", "create_app"]

STATIC_DIR = Path(__file__).parent / "static"
CSRF_HEADER = "x-dear-ai-gui"
_logger = get_logger("gui")


# ******************************************************************************
# * CSRF GUARD
# * State-changing API calls must carry a header browsers never add cross-site
# * without a CORS preflight (which this server does not grant).
# ******************************************************************************
class CsrfHeaderMiddleware:
    """Reject unsafe ``/api`` requests that lack :data:`CSRF_HEADER`."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["path"].startswith("/api/")
            and scope["method"] not in {"GET", "HEAD", "OPTIONS"}
            and CSRF_HEADER.encode() not in dict(scope["headers"])
        ):
            response = JSONResponse(
                {
                    "error": {
                        "code": "FORBIDDEN",
                        "message": "Missing CSRF header.",
                        "retryable": False,
                        "details": {},
                    }
                },
                status_code=403,
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


async def _internal_error(request: Request, exc: Exception) -> Response:
    _logger.exception("Unhandled GUI error", extra={"event": "gui.crash", "path": request.url.path})
    return JSONResponse(
        {
            "error": {
                "code": "INTERNAL",
                "message": "Internal error; see the server log.",
                "retryable": False,
                "details": {},
            }
        },
        status_code=500,
    )


# ******************************************************************************
# * APPLICATION FACTORY
# ******************************************************************************
def create_app(
    settings: GuiSettings | None = None,
    *,
    messenger_factory: Callable[[], AsyncMessenger] | None = None,
) -> Starlette:
    """Build the GUI application.

    Args:
        settings: GUI settings; loaded from the environment when omitted.
        messenger_factory: Builds the messenger; defaults to
            ``AsyncMessenger.from_settings(Settings())``.

    Returns:
        The ASGI application.
    """
    gui = settings or GuiSettings()
    holder = MessengerHolder(
        messenger_factory or (lambda: AsyncMessenger.from_settings(Settings()))
    )

    @contextlib.asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        yield
        await holder.aclose()

    return Starlette(
        routes=[
            *build_routes(holder, gui),
            Mount("/", StaticFiles(directory=STATIC_DIR, html=True)),
        ],
        middleware=[
            Middleware(TrustedHostMiddleware, allowed_hosts=gui.allowed_hosts),
            Middleware(CsrfHeaderMiddleware),
        ],
        exception_handlers={Exception: _internal_error},
        lifespan=lifespan,
    )
