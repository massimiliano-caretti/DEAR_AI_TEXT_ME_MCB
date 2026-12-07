# ==============================================================================
# || NAME     : features/send_image.py
# || FUNCTION : Atomic feature "send_image": MCP tool that sends a picture
# ||            (plot, screenshot) shown inline in the human's chat.
# ==============================================================================
"""Feature: send an inline image."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any

from mcp_types import ToolAnnotations
from pydantic import Field

from .common import Feature, resolve_source, tool_guard

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer

    from .runtime import Runtime

__all__ = ["FEATURE"]


# ******************************************************************************
# * MCP REGISTRATION
# * Tool ``send_image`` (from a server-side path or base64 data).
# ******************************************************************************
def register(server: MCPServer, runtime: Runtime) -> None:
    """Register the feature's tools on ``server``.

    Args:
        server: The MCP server.
        runtime: Shared feature runtime.
    """

    @server.tool(
        name="send_image",
        title="Send an image to the human",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=True,
        ),
    )
    @tool_guard("send_image")
    async def send_image(
        path: Annotated[str | None, Field(description="Image path on the server machine.")] = None,
        base64_data: Annotated[
            str | None, Field(description="Base64 image bytes (alternative to path).")
        ] = None,
        caption: Annotated[
            str | None, Field(description="Optional caption (max 1024 characters).")
        ] = None,
        filename: Annotated[str | None, Field(description="Name shown to the human.")] = None,
    ) -> dict[str, Any]:
        """Send an image (PNG/JPEG plot, chart, screenshot) displayed inline.

        Provide exactly one of ``path`` or ``base64_data``.

        Args:
            path: Image path on the machine running the MCP server.
            base64_data: Base64-encoded image bytes.
            caption: Optional caption.
            filename: Optional display name.

        Returns:
            ``{"sent": true, "message_id": <id>}``.
        """
        messenger = await runtime.messenger()
        source = resolve_source(path, base64_data)
        message_id = await messenger.send_image(source, caption, filename=filename)
        return {"sent": True, "message_id": message_id}


FEATURE = Feature(
    name="send_image",
    summary="Send images shown inline (plots, charts, screenshots).",
    tools=("send_image",),
    resources=(),
    prompts=(),
    register=register,
)
