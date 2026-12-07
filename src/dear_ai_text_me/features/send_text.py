# ==============================================================================
# || NAME     : features/send_text.py
# || FUNCTION : Atomic feature "send_text": MCP tool to text the human and an
# ||            MCP prompt that drafts concise progress updates.
# ==============================================================================
"""Feature: send a text message."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any

from mcp_types import ToolAnnotations
from pydantic import Field

from .common import Feature, tool_guard

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer

    from .runtime import Runtime

__all__ = ["FEATURE"]


# ******************************************************************************
# * MCP REGISTRATION
# * Tool ``send_text`` and prompt ``progress_update``.
# ******************************************************************************
def register(server: MCPServer, runtime: Runtime) -> None:
    """Register the feature's tools and prompts on ``server``.

    Args:
        server: The MCP server.
        runtime: Shared feature runtime.
    """

    @server.tool(
        name="send_text",
        title="Send a text message to the human",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=True,
        ),
    )
    @tool_guard("send_text")
    async def send_text(
        text: Annotated[str, Field(description="Message body. Long text is split automatically.")],
    ) -> dict[str, Any]:
        """Send a plain-text message to the human's chat (e.g. a progress update).

        Args:
            text: Message body; must contain visible characters.

        Returns:
            ``{"sent": true, "message_id": <id of the last message sent>}``.
        """
        messenger = await runtime.messenger()
        return {"sent": True, "message_id": await messenger.send_text(text)}

    @server.prompt(name="progress_update", title="Draft a progress update")
    def progress_update(task: str, status: str, details: str = "") -> str:
        """Ask the model to send a short, factual progress update.

        Args:
            task: What is being worked on.
            status: Current state (e.g. "50% done", "failed", "finished").
            details: Optional numbers or facts worth reporting.

        Returns:
            Prompt text for the model.
        """
        return (
            f"Send the human a progress update with the send_text tool.\n"
            f"Task: {task}\nStatus: {status}\nDetails: {details or 'none'}\n"
            "Write at most three short lines: state, key numbers, next step. "
            "Report facts only; do not speculate."
        )


FEATURE = Feature(
    name="send_text",
    summary="Send plain-text messages (progress updates, results, alerts).",
    tools=("send_text",),
    resources=(),
    prompts=("progress_update",),
    register=register,
)
