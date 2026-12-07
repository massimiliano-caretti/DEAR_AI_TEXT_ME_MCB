# ==============================================================================
# || NAME     : text/__init__.py
# || FUNCTION : Public surface of the text utilities.
# ==============================================================================
"""Text utilities (UTF-16 aware measuring and splitting)."""

from .splitting import require_text, split_text, utf16_len

__all__ = ["require_text", "split_text", "utf16_len"]
