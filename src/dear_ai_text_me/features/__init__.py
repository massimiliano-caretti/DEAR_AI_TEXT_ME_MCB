# ==============================================================================
# || NAME     : features/__init__.py
# || FUNCTION : Public surface of the feature layer (atomic MCP capabilities).
# ==============================================================================
"""Atomic features, each exposing its own MCP tools, resources and prompts."""

from .common import Feature
from .registry import ALL_FEATURES, select_features
from .runtime import Runtime

__all__ = ["ALL_FEATURES", "Feature", "Runtime", "select_features"]
