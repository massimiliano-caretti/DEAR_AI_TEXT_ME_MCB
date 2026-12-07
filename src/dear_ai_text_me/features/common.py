# ==============================================================================
# || NAME     : features/common.py
# || FUNCTION : Building blocks shared by feature modules: the Feature record,
# ||            the error-isolating tool guard and attachment source parsing.
# ==============================================================================
"""Shared feature helpers.

:func:`tool_guard` is what keeps the MCP server alive: whatever happens inside
a tool, the client receives an ``is_error`` result whose text content *and*
``structuredContent`` are the JSON error envelope (``code``, ``message``,
``retryable``, ``details``), and the failure is traced with its latency.
Unexpected exceptions are logged with their traceback and reported as
``INTERNAL`` without leaking internals.
"""

from __future__ import annotations

import functools
import json
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ParamSpec, TypeVar

from mcp_types import CallToolResult, TextContent

from ..attachments.loader import AttachmentSource, decode_base64
from ..core.errors import DearAIError, ErrorCode, InvalidInputError
from ..observability.tracing import traced

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer

    from .runtime import Runtime

__all__ = ["Feature", "error_result", "resolve_source", "tool_guard"]

P = ParamSpec("P")
R = TypeVar("R")


# ******************************************************************************
# * FEATURE RECORD
# * Describes one atomic capability and how it registers itself on MCP.
# ******************************************************************************
@dataclass(frozen=True, slots=True)
class Feature:
    """An atomic capability that can be enabled or disabled independently.

    Attributes:
        name: Identifier used in ``DEAR_AI_FEATURES``.
        summary: One-line description.
        tools: Names of the MCP tools it registers.
        resources: URIs of the MCP resources it registers.
        prompts: Names of the MCP prompts it registers.
        register: Callable adding the tools/resources/prompts to a server.
    """

    name: str
    summary: str
    tools: tuple[str, ...]
    resources: tuple[str, ...]
    prompts: tuple[str, ...]
    register: Callable[[MCPServer, Runtime], None]

    def describe(self) -> dict[str, object]:
        """Return a JSON-serialisable description."""
        return {
            "name": self.name,
            "summary": self.summary,
            "tools": list(self.tools),
            "resources": list(self.resources),
            "prompts": list(self.prompts),
        }


# ******************************************************************************
# * TOOL GUARD
# * Converts every failure into a structured MCP tool error and traces it.
# ******************************************************************************
def tool_guard(
    name: str,
) -> Callable[
    [Callable[P, Coroutine[Any, Any, R]]], Callable[P, Coroutine[Any, Any, R | CallToolResult]]
]:
    """Isolate a tool's failures and trace its execution.

    Args:
        name: Tool name, used for the ``mcp.tool.<name>`` trace event.

    Returns:
        A decorator preserving the tool's signature and docstring.
    """

    def decorate(
        func: Callable[P, Coroutine[Any, Any, R]],
    ) -> Callable[P, Coroutine[Any, Any, R | CallToolResult]]:
        traced_func = traced(f"mcp.tool.{name}")(func)

        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | CallToolResult:
            try:
                return await traced_func(*args, **kwargs)
            except DearAIError as exc:
                return error_result(exc)
            except Exception as exc:
                return error_result(
                    DearAIError(
                        f"Internal error in tool '{name}' ({type(exc).__name__}). "
                        "See the server log for details.",
                        code=ErrorCode.INTERNAL,
                    )
                )

        return wrapper

    return decorate


def error_result(error: DearAIError) -> CallToolResult:
    """Build an ``is_error`` tool result carrying the JSON error envelope.

    Args:
        error: The structured error.

    Returns:
        A result whose text and structured content are ``error.to_dict()``.
    """
    envelope = {"error": error.to_dict()}
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(envelope))],
        structured_content=envelope,
        is_error=True,
    )


# ******************************************************************************
# * ATTACHMENT SOURCE PARSING
# * Exactly one of ``path`` / ``base64_data`` must be provided by the client.
# ******************************************************************************
def resolve_source(path: str | None, base64_data: str | None) -> AttachmentSource:
    """Return the attachment source described by tool arguments.

    Args:
        path: Filesystem path on the server machine.
        base64_data: Base64-encoded file content.

    Returns:
        A path or bytes accepted by the attachment loader.

    Raises:
        InvalidInputError: If both or neither argument is provided.
    """
    if bool(path) == bool(base64_data):
        raise InvalidInputError("Provide exactly one of 'path' or 'base64_data'.")
    return path if path else decode_base64(base64_data or "")
