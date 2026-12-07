# ==============================================================================
# || NAME     : attachments/__init__.py
# || FUNCTION : Public surface of the attachment loader.
# ==============================================================================
"""Attachment loading (paths, bytes, file objects, base64)."""

from .loader import AttachmentSource, decode_base64, load_attachment

__all__ = ["AttachmentSource", "decode_base64", "load_attachment"]
