# ==============================================================================
# || NAME     : mcp_server/server.py
# || FUNCTION : Assemble the MCP server from the enabled features and run it
# ||            over stdio, Streamable HTTP or SSE.
# ==============================================================================
"""MCP server assembly and command-line entry point.

Run it with ``dear-ai-mcp`` (installed script) or
``python -m dear_ai_text_me.mcp_server``. Transport, host, port and enabled
features come from :class:`~dear_ai_text_me.core.settings.Settings`.
"""

from __future__ import annotations

import contextlib
import sys
from collections.abc import AsyncIterator

from mcp.server.mcpserver import MCPServer
from pydantic import ValidationError

from .. import __version__
from ..core.settings import Settings
from ..features.registry import select_features
from ..features.runtime import Runtime
from ..observability.logging import configure_logging, get_logger

__all__ = ["build_server", "main", "run"]

_logger = get_logger("mcp_server")

INSTRUCTIONS = """\
Dear AI, Text Me connects you to a human through a messaging app (Telegram by
default). Use send_text for short factual updates, send_image for plots,
send_file for documents, ask_human when a decision needs the human, and
read_inbox to pick up instructions the human sent on their own. A failed tool
returns {"error": {code, message, retryable, details}}; read the message and
the hint in details before retrying."""


# ******************************************************************************
# * SERVER FACTORY
# * Builds an MCPServer and lets each enabled feature register itself.
# ******************************************************************************
def build_server(settings: Settings | None = None, *, runtime: Runtime | None = None) -> MCPServer:
    """Create the MCP server.

    Args:
        settings: Configuration; loaded from the environment when omitted.
        runtime: Pre-built runtime (tests inject one with a fake backend).

    Returns:
        A configured, not yet running, :class:`MCPServer`.
    """
    resolved = settings or (runtime.settings if runtime else Settings())
    shared = runtime or Runtime(resolved)
    features = select_features(resolved.features)
    shared.enabled_features = [feature.name for feature in features]

    @contextlib.asynccontextmanager
    async def lifespan(_: MCPServer) -> AsyncIterator[Runtime]:
        async with shared.session():
            yield shared

    server: MCPServer = MCPServer(
        name=resolved.mcp_server_name,
        title="Dear AI, Text Me",
        version=__version__,
        instructions=INSTRUCTIONS,
        lifespan=lifespan,
        log_level=resolved.log_level,
    )
    for feature in features:
        feature.register(server, shared)
    _logger.info(
        "MCP server built with features: %s",
        ", ".join(shared.enabled_features) or "none",
        extra={"event": "mcp.build", "features": shared.enabled_features},
    )
    return server


# ******************************************************************************
# * RUNNERS
# * Programmatic ``run`` and the console-script ``main``.
# ******************************************************************************
def run(settings: Settings | None = None) -> None:
    """Configure logging and serve until interrupted.

    Args:
        settings: Configuration; loaded from the environment when omitted.
    """
    resolved = settings or Settings()
    configure_logging(resolved)
    server = build_server(resolved)
    if resolved.mcp_transport == "stdio":
        server.run("stdio")
    else:
        server.run(resolved.mcp_transport, host=resolved.mcp_host, port=resolved.mcp_port)


def main() -> int:
    """Console entry point (``dear-ai-mcp``).

    Returns:
        Process exit code: 0 on clean exit, 2 on invalid configuration.
    """
    try:
        settings = Settings()
    except ValidationError as exc:
        print(f"dear-ai-mcp: invalid configuration\n{exc}", file=sys.stderr)
        return 2
    try:
        run(settings)
    except KeyboardInterrupt:
        return 0
    return 0
