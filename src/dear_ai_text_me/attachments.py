"""Helpers for normalising attachments (images, documents) before upload.

An AI assistant may want to send a plot it just rendered, a CSV it produced, or
a PDF report. The source of those bytes varies: a path on disk, an in-memory
``bytes`` object, or an open binary file. This module hides that variety behind
a single, agnostic entry point, :func:`open_attachment`, so the messaging
backends never have to care where the data came from.

The library deliberately does **not** depend on any plotting library. It only
moves bytes. Turning a Matplotlib/Plotly figure into PNG bytes is left to the
caller (see ``examples/02_send_matplotlib_plot.py``), which keeps the core
dependency-free and framework-agnostic.
"""

from __future__ import annotations

import io
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Union

__all__ = ["AttachmentSource", "open_attachment"]

# An attachment can be provided as any of these types.
AttachmentSource = Union[str, "os.PathLike[str]", bytes, bytearray, IO[bytes]]

# Fallback name used when a filename cannot be inferred from the source.
_DEFAULT_FILENAME = "attachment.bin"


# =============================================================================
# Normalisation
# =============================================================================
@contextmanager
def open_attachment(
    source: AttachmentSource,
    filename: str | None = None,
) -> Iterator[tuple[str, IO[bytes]]]:
    """Yield a ``(filename, binary_stream)`` pair for any supported source.

    This is a context manager so that file handles opened on behalf of the
    caller are always closed, even if the upload raises.

    Parameters
    ----------
    source:
        One of:

        * a filesystem path (``str`` or :class:`os.PathLike`),
        * raw ``bytes`` / ``bytearray``,
        * an already-open binary file object (anything with ``read``).
    filename:
        Overrides the inferred filename. Required when ``source`` is raw bytes
        and you want a meaningful name in the chat.

    Yields
    ------
    tuple[str, IO[bytes]]
        The resolved filename and a readable binary stream positioned at the
        start of the data.

    Raises
    ------
    TypeError
        If ``source`` is of an unsupported type.
    FileNotFoundError
        If ``source`` is a path that does not exist.
    """
    # --- Case 1: a filesystem path ------------------------------------- #
    if isinstance(source, (str, os.PathLike)):
        path = Path(source)
        resolved_name = filename or path.name
        with path.open("rb") as handle:
            yield resolved_name, handle
        return

    # --- Case 2: raw bytes --------------------------------------------- #
    if isinstance(source, (bytes, bytearray)):
        resolved_name = filename or _DEFAULT_FILENAME
        stream = io.BytesIO(bytes(source))
        try:
            yield resolved_name, stream
        finally:
            stream.close()
        return

    # --- Case 3: an already-open binary file object -------------------- #
    if hasattr(source, "read"):
        inferred = getattr(source, "name", None)
        # ``name`` may be an int (a raw file descriptor) or a full path.
        if isinstance(inferred, str):
            inferred = os.path.basename(inferred)
        else:
            inferred = None
        resolved_name = filename or inferred or _DEFAULT_FILENAME
        # We do not own this handle, so we must not close it.
        yield resolved_name, source  # type: ignore[misc]
        return

    raise TypeError(
        "Unsupported attachment source: expected a path, bytes, or a binary "
        f"file object, got {type(source).__name__!r}."
    )
