# ==============================================================================
# || NAME     : tests/unit/test_text_and_attachments.py
# || FUNCTION : Unit tests for UTF-16 text splitting and attachment loading.
# ==============================================================================
"""Text and attachment utilities tests."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import pytest

from dear_ai_text_me import AttachmentError, ErrorCode, InvalidInputError, load_attachment
from dear_ai_text_me.attachments import decode_base64
from dear_ai_text_me.text import require_text, split_text, utf16_len


# ******************************************************************************
# * TEXT
# ******************************************************************************
def test_utf16_len_counts_astral_characters_twice() -> None:
    assert utf16_len("abc") == 3
    assert utf16_len("😀") == 2
    assert utf16_len("é😀") == 3


def test_short_text_is_a_single_chunk() -> None:
    assert split_text("hello", 4096) == ["hello"]


def test_split_respects_utf16_limit_with_emoji() -> None:
    text = "😀" * 3000  # 6000 UTF-16 units
    chunks = split_text(text, 4096)
    assert len(chunks) == 2
    assert all(utf16_len(chunk) <= 4096 for chunk in chunks)
    assert "".join(chunks) == text


def test_split_prefers_line_boundaries() -> None:
    lines = [f"line {i:04d}\n" for i in range(1000)]
    chunks = split_text("".join(lines), 100)
    assert all(chunk.endswith("\n") for chunk in chunks)
    assert "".join(chunks) == "".join(lines)


def test_split_hard_splits_a_long_line() -> None:
    chunks = split_text("a" * 250, 100)
    assert [len(c) for c in chunks] == [100, 100, 50]


def test_split_drops_whitespace_only_chunks() -> None:
    assert split_text("   ", 10) == []
    chunks = split_text("a" * 10 + "\n" * 30, 10)
    assert chunks == ["a" * 10]


def test_split_rejects_tiny_limit() -> None:
    with pytest.raises(ValueError, match="at least 2"):
        split_text("abc", 1)


@pytest.mark.parametrize("value", ["", "   \n", None, 5])
def test_require_text_rejects_blank_or_non_string(value: object) -> None:
    with pytest.raises(InvalidInputError):
        require_text(value)


# ******************************************************************************
# * ATTACHMENTS
# ******************************************************************************
async def test_load_from_path(tmp_path: Path) -> None:
    file = tmp_path / "plot.png"
    file.write_bytes(b"PNG")
    attachment = await load_attachment(file)
    assert (attachment.filename, attachment.data, attachment.mime_type) == (
        "plot.png",
        b"PNG",
        "image/png",
    )


async def test_load_from_str_path_with_override_name(tmp_path: Path) -> None:
    file = tmp_path / "data.csv"
    file.write_bytes(b"a,b")
    attachment = await load_attachment(str(file), "renamed.csv")
    assert attachment.filename == "renamed.csv" and attachment.mime_type == "text/csv"


async def test_load_from_bytes_and_memoryview() -> None:
    assert (await load_attachment(b"xyz")).filename == "attachment.bin"
    assert (await load_attachment(memoryview(b"xyz"), "a.txt")).data == b"xyz"


async def test_load_from_binary_stream_keeps_it_open(tmp_path: Path) -> None:
    file = tmp_path / "log.txt"
    file.write_bytes(b"log")
    with file.open("rb") as handle:
        attachment = await load_attachment(handle)
        assert not handle.closed
    assert attachment.filename == "log.txt"


async def test_text_stream_is_rejected() -> None:
    with pytest.raises(InvalidInputError, match="binary"):
        await load_attachment(io.StringIO("text"))  # type: ignore[arg-type]


async def test_missing_path_raises_not_found(tmp_path: Path) -> None:
    with pytest.raises(AttachmentError) as excinfo:
        await load_attachment(tmp_path / "nope.png")
    assert excinfo.value.code is ErrorCode.ATTACHMENT_NOT_FOUND


async def test_directory_path_raises_unreadable(tmp_path: Path) -> None:
    with pytest.raises(AttachmentError) as excinfo:
        await load_attachment(tmp_path)
    assert excinfo.value.code is ErrorCode.ATTACHMENT_UNREADABLE


async def test_empty_payload_is_rejected() -> None:
    with pytest.raises(InvalidInputError, match="empty"):
        await load_attachment(b"")


async def test_unsupported_type_is_rejected() -> None:
    with pytest.raises(InvalidInputError, match="Unsupported"):
        await load_attachment(123)  # type: ignore[arg-type]


async def test_allowed_dirs_block_outside_paths(tmp_path: Path) -> None:
    inside = tmp_path / "ok"
    inside.mkdir()
    (inside / "a.txt").write_bytes(b"1")
    (tmp_path / "secret.txt").write_bytes(b"2")
    assert (await load_attachment(inside / "a.txt", allowed_dirs=[inside])).data == b"1"
    with pytest.raises(AttachmentError) as excinfo:
        await load_attachment(inside / ".." / "secret.txt", allowed_dirs=[inside])
    assert excinfo.value.code is ErrorCode.ATTACHMENT_FORBIDDEN


async def test_filename_is_sanitised() -> None:
    attachment = await load_attachment(b"x", "../../etc/pa\x00sswd")
    assert attachment.filename == "passwd"


def test_decode_base64_accepts_data_url() -> None:
    encoded = base64.b64encode(b"hello").decode()
    assert decode_base64(encoded) == b"hello"
    assert decode_base64(f"data:image/png;base64,{encoded}") == b"hello"
    with pytest.raises(InvalidInputError):
        decode_base64("not base64!!")
