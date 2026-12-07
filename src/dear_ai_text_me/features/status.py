# ==============================================================================
# || NAME     : features/status.py
# || FUNCTION : Atomic feature "status": connectivity check tool plus read-only
# ||            resources exposing status, redacted configuration and features.
# ==============================================================================
"""Feature: health, configuration and capability introspection."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from mcp_types import ToolAnnotations

from ..core.errors import DearAIError
from .common import Feature, tool_guard

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer

    from .runtime import Runtime

__all__ = ["FEATURE"]


# ******************************************************************************
# * MCP REGISTRATION
# * Tool ``check_connection``; resources status, config and features.
# ******************************************************************************
def register(server: MCPServer, runtime: Runtime) -> None:
    """Register the feature's tools and resources on ``server``.

    Args:
        server: The MCP server.
        runtime: Shared feature runtime.
    """

    @server.tool(
        name="check_connection",
        title="Check the messaging connection",
        annotations=ToolAnnotations(
            read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True
        ),
    )
    @tool_guard("check_connection")
    async def check_connection() -> dict[str, Any]:
        """Verify credentials and connectivity without sending a message.

        Returns:
            Backend identity (bot username, target chat) and inbound statistics.
        """
        messenger = await runtime.messenger()
        return await messenger.status()

    @server.resource(
        "dear-ai://status",
        name="status",
        mime_type="application/json",
        description="Live connectivity status (never raises; errors are reported inline).",
    )
    async def status_resource() -> str:
        """Return the live status as JSON, with errors reported inline."""
        try:
            messenger = await runtime.messenger()
            payload: dict[str, Any] = {"ok": True, **await messenger.status()}
        except DearAIError as exc:
            payload = {"ok": False, "error": exc.to_dict()}
        return json.dumps(payload)

    @server.resource(
        "dear-ai://config",
        name="config",
        mime_type="application/json",
        description="Active configuration with secrets redacted.",
    )
    def config_resource() -> str:
        """Return the active configuration with the token masked."""
        return json.dumps(runtime.settings.public_view())

    @server.resource(
        "dear-ai://features",
        name="features",
        mime_type="application/json",
        description="Enabled and available features with their tools and prompts.",
    )
    def features_resource() -> str:
        """Return every feature and whether it is enabled."""
        from .registry import ALL_FEATURES

        return json.dumps(
            [
                {**feature.describe(), "enabled": feature.name in runtime.enabled_features}
                for feature in ALL_FEATURES
            ]
        )


FEATURE = Feature(
    name="status",
    summary="Check connectivity; expose status, redacted config and features.",
    tools=("check_connection",),
    resources=("dear-ai://status", "dear-ai://config", "dear-ai://features"),
    prompts=(),
    register=register,
)
