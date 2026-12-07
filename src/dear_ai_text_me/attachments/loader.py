# ==============================================================================
# || NAME     : attachments/loader.py
# || FUNCTION : Turn any attachment source (path, bytes, file object, base64)
# ||            into an in-memory Attachment without blocking the event loop.
# ==============================================================================
"""Attachment normalisation.

Loading the whole payload into memory up front has two benefits: uploads can
be retried safely (a consumed stream would otherwise be re-sent empty), and no
file handle outlives the call. Backend upload limits (tens of megabytes) keep
memory use bounded. File I/O runs in a worker thread via :mod:`anyio`.
"""

from __future__ import annotations

import base64
import binascii
import mimetypes
import os
from collections.abc import Sequence
from pathlib import Path
from typing import IO, Union

import anyio

from ..core.errors import AttachmentError, ErrorCode, InvalidInputError
from ..core.models import Attachment

__all__ = ["AttachmentSource", "decode_base64", "load_attachment"]

AttachmentSource = Union[str, "os.PathLike[str]", bytes, bytearray, memoryview, IO[bytes]]
_FALLBACK_NAME = "attachment.bin"


# ******************************************************************************
# * PUBLIC ENTRY POINT
# * Dispatch on the source type and validate the result.
# ******************************************************************************
async def load_attachment(
    source: AttachmentSource,
    filename: str | None = None,
    *,
    allowed_dirs: Sequence[Path] = (),
) -> Attachment:
    """Load ``source`` fully into memory.

    Args:
        source: A filesystem path, raw bytes, or an open binary file object.
        filename: Overrides the name shown to the recipient.
        allowed_dirs: When non-empty, a path source must resolve inside one of
            these directories (protects against unintended file disclosure).

    Returns:
        The loaded :class:`Attachment`.

    Raises:
        AttachmentError: The path is missing, unreadable or not allowed.
        InvalidInputError: The source type is unsupported or the data is empty.
    """
    if isinstance(source, (str, os.PathLike)):
        name, data = await _read_path(Path(source), allowed_dirs)
    elif isinstance(source, (bytes, bytearray, memoryview)):
        name, data = _FALLBACK_NAME, bytes(source)
    elif hasattr(source, "read"):
        name, data = await _read_stream(source)
    else:
        raise InvalidInputError(
            "Unsupported attachment source: expected a path, bytes or a binary file "
            f"object, got {type(source).__name__}."
        )

    if not data:
        raise InvalidInputError("Attachment is empty; backends reject zero-byte files.")
    resolved_name = _safe_filename(filename or name)
    mime_type = mimetypes.guess_type(resolved_name)[0] or "application/octet-stream"
    return Attachment(filename=resolved_name, data=data, mime_type=mime_type)


def decode_base64(payload: str) -> bytes:
    """Decode a base64 string (data-URL prefixes are accepted).

    Args:
        payload: Base64 text, optionally prefixed with ``data:<mime>;base64,``.

    Returns:
        The decoded bytes.

    Raises:
        InvalidInputError: If ``payload`` is not valid base64.
    """
    _, _, encoded = payload.rpartition("base64,")
    try:
        return base64.b64decode(encoded.strip(), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InvalidInputError("base64_data is not valid base64.") from exc


# ******************************************************************************
# * SOURCE READERS
# * Non-blocking path and stream readers with precise error mapping.
# ******************************************************************************
async def _read_path(path: Path, allowed_dirs: Sequence[Path]) -> tuple[str, bytes]:
    """Read a file after enforcing the optional directory allow-list."""
    expanded = await anyio.Path(path).expanduser()
    resolved = Path(await expanded.resolve())
    if allowed_dirs and not any(resolved.is_relative_to(root) for root in allowed_dirs):
        raise AttachmentError(
            f"Path {str(path)!r} is outside the allowed attachment directories.",
            code=ErrorCode.ATTACHMENT_FORBIDDEN,
            details={"allowed_dirs": [str(d) for d in allowed_dirs]},
        )
    try:
        data = await anyio.Path(resolved).read_bytes()
    except FileNotFoundError as exc:
        raise AttachmentError(
            f"Attachment not found: {str(path)!r}.", code=ErrorCode.ATTACHMENT_NOT_FOUND
        ) from exc
    except OSError as exc:
        raise AttachmentError(
            f"Cannot read attachment {str(path)!r}: {exc.strerror or type(exc).__name__}."
        ) from exc
    return resolved.name, data


async def _read_stream(stream: IO[bytes]) -> tuple[str, bytes]:
    """Read an already-open file object in a worker thread (caller owns it)."""
    try:
        data = await anyio.to_thread.run_sync(stream.read)
    except OSError as exc:
        raise AttachmentError(f"Cannot read attachment stream: {exc}.") from exc
    if not isinstance(data, (bytes, bytearray)):
        raise InvalidInputError("File object must be opened in binary mode ('rb').")
    raw_name = getattr(stream, "name", None)
    name = os.path.basename(raw_name) if isinstance(raw_name, str) else _FALLBACK_NAME
    return name, bytes(data)


def _safe_filename(name: str) -> str:
    """Strip directory components and control characters from ``name``."""
    base = os.path.basename(name.replace("\\", "/")).strip()
    cleaned = "".join(char for char in base if char.isprintable())
    return cleaned or _FALLBACK_NAME
