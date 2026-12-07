# ==============================================================================
# || NAME     : text/splitting.py
# || FUNCTION : Measure text in UTF-16 code units and split it into chunks that
# ||            respect a backend length limit without breaking characters.
# ==============================================================================
"""UTF-16 aware text utilities.

Messaging APIs such as Telegram measure length in UTF-16 code units: an emoji
outside the Basic Multilingual Plane counts as **two** units although Python
sees one character. Splitting on ``len(text)`` therefore produces chunks the
backend rejects. These helpers measure and split correctly, prefer newline
boundaries, never cut a character in half, and drop whitespace-only chunks
(which backends reject as "empty").
"""

from __future__ import annotations

from ..core.errors import InvalidInputError

__all__ = ["require_text", "split_text", "utf16_len"]


# ******************************************************************************
# * MEASUREMENT AND VALIDATION
# * Length in UTF-16 units and a guard against empty messages.
# ******************************************************************************
def utf16_len(text: str) -> int:
    """Return the length of ``text`` in UTF-16 code units.

    Args:
        text: Any string.

    Returns:
        Number of UTF-16 code units (astral characters count twice).
    """
    return len(text) + sum(1 for char in text if ord(char) > 0xFFFF)


def require_text(text: object, *, field: str = "text") -> str:
    """Validate that ``text`` is a string with visible content.

    Args:
        text: Value to validate.
        field: Field name used in the error message.

    Returns:
        The original string.

    Raises:
        InvalidInputError: If ``text`` is not a string or is blank.
    """
    if not isinstance(text, str):
        raise InvalidInputError(f"{field} must be a string, got {type(text).__name__}.")
    if not text.strip():
        raise InvalidInputError(f"{field} must not be empty or whitespace only.")
    return text


# ******************************************************************************
# * SPLITTING
# * Line-preserving chunking with a code-point-safe hard split fallback.
# ******************************************************************************
def split_text(text: str, limit: int) -> list[str]:
    """Split ``text`` into chunks of at most ``limit`` UTF-16 code units.

    Args:
        text: The text to split.
        limit: Maximum chunk length in UTF-16 code units (must be >= 2).

    Returns:
        Non-blank chunks whose concatenation equals ``text`` minus any
        whitespace-only chunk.

    Raises:
        ValueError: If ``limit`` is smaller than 2.
    """
    if limit < 2:
        raise ValueError("limit must be at least 2 UTF-16 code units.")
    if utf16_len(text) <= limit:
        return [text] if text.strip() else []

    chunks: list[str] = []
    current, current_len = "", 0
    for line in text.splitlines(keepends=True):
        for piece in _hard_split(line, limit):
            piece_len = utf16_len(piece)
            if current_len + piece_len > limit:
                chunks.append(current)
                current, current_len = "", 0
            current += piece
            current_len += piece_len
    chunks.append(current)
    return [chunk for chunk in chunks if chunk.strip()]


def _hard_split(line: str, limit: int) -> list[str]:
    """Cut a single line into pieces of at most ``limit`` UTF-16 units."""
    if utf16_len(line) <= limit:
        return [line]
    pieces: list[str] = []
    piece, piece_len = "", 0
    for char in line:
        width = 2 if ord(char) > 0xFFFF else 1
        if piece_len + width > limit:
            pieces.append(piece)
            piece, piece_len = "", 0
        piece += char
        piece_len += width
    pieces.append(piece)
    return pieces
