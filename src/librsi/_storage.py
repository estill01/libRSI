"""Lossless local storage envelope. Never part of a record's semantic identity."""

from __future__ import annotations

import base64
import hashlib
import zlib

# Oversize records retain the previous plain encoding. Neither an envelope nor
# its declared length can authorize unbounded decompression.
_MIN_SIZE = 4096
_MAX_SIZE = 64 * 1024 * 1024
_PREFIX = "librsi:zlib:1:"
_MAGIC = _PREFIX.encode("ascii")
_HEADER_SIZE = len(_MAGIC) + 4 + 32


def compress_bytes(content: bytes) -> bytes:
    """Wrap worthwhile payloads in a versioned size- and digest-checked frame."""
    if not _MIN_SIZE <= len(content) <= _MAX_SIZE:
        return content
    encoded = zlib.compress(content, level=1)
    if (_HEADER_SIZE + len(encoded)) * 4 >= len(content) * 3:
        return content
    return _MAGIC + len(content).to_bytes(4) + hashlib.sha256(content).digest() + encoded


def decompress_bytes(content: bytes) -> bytes:
    if not content.startswith(_MAGIC) or not _HEADER_SIZE < len(content) <= _MAX_SIZE:
        raise ValueError("unsupported compressed record envelope")
    length = int.from_bytes(content[len(_MAGIC) : len(_MAGIC) + 4])
    if not 0 < length <= _MAX_SIZE:
        raise ValueError("compressed record exceeds size bounds")
    decoder = zlib.decompressobj()
    try:
        data = decoder.decompress(content[_HEADER_SIZE:], length + 1)
    except zlib.error as error:
        raise ValueError("corrupt compressed record") from error
    if (
        len(data) != length
        or not decoder.eof
        or decoder.unused_data
        or decoder.unconsumed_tail
        or hashlib.sha256(data).digest() != content[_HEADER_SIZE - 32 : _HEADER_SIZE]
    ):
        raise ValueError("compressed record length, stream or digest mismatch")
    return data


def encode_text(serialized: str) -> str:
    """Keep the original SQLite TEXT column compatible with mixed histories."""
    content = serialized.encode("utf-8")
    compressed = compress_bytes(content)
    if compressed is content:
        return serialized
    return _PREFIX + base64.b64encode(compressed[len(_MAGIC) :]).decode("ascii")


def decode_text(payload: str) -> str:
    if not isinstance(payload, str):
        raise ValueError("stored record must be text")
    if not payload.startswith("librsi:"):
        return payload
    if not payload.startswith(_PREFIX) or len(payload) > len(_PREFIX) + _MAX_SIZE * 4 // 3 + 4:
        raise ValueError("unsupported compressed record encoding")
    encoded = base64.b64decode(payload[len(_PREFIX) :], validate=True)
    return decompress_bytes(_MAGIC + encoded).decode("utf-8")
