# ==============================================================================
# || NAME     : features/ask.py
# || FUNCTION : Atomic feature "ask": MCP tool that asks the human a question
# ||            and blocks until the reply (human-in-the-loop decisions).
# ==============================================================================
"""Feature: ask the human and wait for the answer."""

from __future__ import annotations

import time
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
# * Tool ``ask_human`` and prompt ``request_approval``.
# ******************************************************************************
def register(server: MCPServer, runtime: Runtime) -> None:
    """Register the feature's tools and prompts on ``server``.

    Args:
        server: The MCP server.
        runtime: Shared feature runtime.
    """

    @server.tool(
        name="ask_human",
        title="Ask the human and wait for the reply",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=True,
        ),
    )
    @tool_guard("ask_human")
    async def ask_human(
        question: Annotated[
            str, Field(description="Question to send. Offer explicit options, e.g. '(yes/no)'.")
        ],
        timeout_seconds: Annotated[
            float | None,
            Field(gt=0, le=86_400, description="Seconds to wait; default from server settings."),
        ] = None,
    ) -> dict[str, Any]:
        """Send a question and wait for the first reply written after it.

        A timeout is a normal outcome (``answered: false``), not an error.

        Args:
            question: The question text.
            timeout_seconds: Maximum wait in seconds.

        Returns:
            ``answered``, ``answer``, ``sender``, ``sent_at`` and ``waited_seconds``.
        """
        messenger = await runtime.messenger()
        started = time.monotonic()
        reply = await messenger.ask_message(question, timeout=timeout_seconds)
        waited = round(time.monotonic() - started, 3)
        if reply is None:
            return {
                "answered": False,
                "answer": None,
                "sender": None,
                "sent_at": None,
                "waited_seconds": waited,
            }
        data = reply.to_dict()
        return {
            "answered": True,
            "answer": reply.text,
            "sender": data["sender"],
            "sent_at": data["sent_at"],
            "waited_seconds": waited,
        }

    @server.prompt(name="request_approval", title="Ask the human to approve an action")
    def request_approval(action: str, consequences: str = "") -> str:
        """Ask the model to obtain explicit approval before acting.

        Args:
            action: The action that needs approval.
            consequences: Cost, risk or irreversibility worth stating.

        Returns:
            Prompt text for the model.
        """
        return (
            "Before proceeding, call the ask_human tool with a single yes/no question.\n"
            f"Action: {action}\nConsequences: {consequences or 'not stated'}\n"
            "Proceed only if the answer clearly means yes. If the answer is no, unclear, "
            "or the call times out, do not perform the action and report that."
        )


FEATURE = Feature(
    name="ask",
    summary="Ask the human a question and wait for the reply (human-in-the-loop).",
    tools=("ask_human",),
    resources=(),
    prompts=("request_approval",),
    register=register,
)
