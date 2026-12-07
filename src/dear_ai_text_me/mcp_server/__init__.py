# ==============================================================================
# || NAME     : mcp_server/__init__.py
# || FUNCTION : Public surface of the MCP server package.
# ==============================================================================
"""Model Context Protocol server (requires the ``mcp`` extra)."""

from .server import INSTRUCTIONS, build_server, main, run

__all__ = ["INSTRUCTIONS", "build_server", "main", "run"]
