# ==============================================================================
# || NAME     : features/send_file.py
# || FUNCTION : Atomic feature "send_file": MCP tool that delivers any file
# ||            (CSV, PDF, logs) as a download in the human's chat.
# ==============================================================================
"""Feature: send a file as a document."""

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
# * Tool ``send_file`` (from a server-side path or base64 data).
# ******************************************************************************
def register(server: MCPServer, runtime: Runtime) -> None:
    """Register the feature's tools on ``server``.

    Args:
        server: The MCP server.
        runtime: Shared feature runtime.
    """

    @server.tool(
        name="send_file",
        title="Send a file to the human",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=True,
        ),
    )
    @tool_guard("send_file")
    async def send_file(
        path: Annotated[str | None, Field(description="File path on the server machine.")] = None,
        base64_data: Annotated[
            str | None, Field(description="Base64 file bytes (alternative to path).")
        ] = None,
        caption: Annotated[
            str | None, Field(description="Optional caption (max 1024 characters).")
        ] = None,
        filename: Annotated[str | None, Field(description="Name shown to the human.")] = None,
    ) -> dict[str, Any]:
        """Send any file (CSV, PDF, log, archive) as a downloadable document.

        Provide exactly one of ``path`` or ``base64_data``.

        Args:
            path: File path on the machine running the MCP server.
            base64_data: Base64-encoded file bytes.
            caption: Optional caption.
            filename: Optional display name.

        Returns:
            ``{"sent": true, "message_id": <id>}``.
        """
        messenger = await runtime.messenger()
        source = resolve_source(path, base64_data)
        message_id = await messenger.send_file(source, caption, filename=filename)
        return {"sent": True, "message_id": message_id}


FEATURE = Feature(
    name="send_file",
    summary="Send any file as a downloadable document.",
    tools=("send_file",),
    resources=(),
    prompts=(),
    register=register,
)
