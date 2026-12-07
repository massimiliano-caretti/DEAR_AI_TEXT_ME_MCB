# ==============================================================================
# || NAME     : mcp_server/__main__.py
# || FUNCTION : Allows ``python -m dear_ai_text_me.mcp_server``.
# ==============================================================================
"""Module entry point for the MCP server."""

import sys

from .server import main

sys.exit(main())
