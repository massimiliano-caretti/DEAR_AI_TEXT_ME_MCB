# ==============================================================================
# || NAME     : features/inbox.py
# || FUNCTION : Atomic feature "inbox": MCP tool that reads messages the human
# ||            sent on their own initiative (commands such as "stop").
# ==============================================================================
"""Feature: read the human's messages."""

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
# * Tool ``read_inbox`` and prompt ``check_for_instructions``.
# ******************************************************************************
def register(server: MCPServer, runtime: Runtime) -> None:
    """Register the feature's tools and prompts on ``server``.

    Args:
        server: The MCP server.
        runtime: Shared feature runtime.
    """

    @server.tool(
        name="read_inbox",
        title="Read messages from the human",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=True,
        ),
    )
    @tool_guard("read_inbox")
    async def read_inbox(
        wait_seconds: Annotated[
            float, Field(gt=0, le=300, description="Seconds to wait for the first message.")
        ] = 5.0,
        max_messages: Annotated[
            int, Field(ge=1, le=100, description="Maximum number of messages returned.")
        ] = 20,
    ) -> dict[str, Any]:
        """Return messages the human sent that have not been read yet.

        Each message is returned once. Use it between work steps to pick up
        instructions such as "stop" or "status".

        Args:
            wait_seconds: How long to wait for the first message.
            max_messages: Upper bound on returned messages.

        Returns:
            ``{"count": n, "messages": [...]}`` oldest first.
        """
        messenger = await runtime.messenger()
        messages = await messenger.receive(timeout=wait_seconds, max_messages=max_messages)
        return {"count": len(messages), "messages": [m.to_dict() for m in messages]}

    @server.prompt(name="check_for_instructions", title="Check for new instructions")
    def check_for_instructions() -> str:
        """Ask the model to check the inbox and obey new instructions.

        Returns:
            Prompt text for the model.
        """
        return (
            "Call read_inbox. If the human asked you to stop, pause or change course, "
            "follow that instruction before doing anything else and confirm it with "
            "send_text. If there are no messages, continue the current task."
        )


FEATURE = Feature(
    name="inbox",
    summary="Read messages the human sent (commands, corrections).",
    tools=("read_inbox",),
    resources=(),
    prompts=("check_for_instructions",),
    register=register,
)
