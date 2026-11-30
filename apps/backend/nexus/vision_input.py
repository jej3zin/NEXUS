"""Bounded PNG input for the local vision provider."""

from base64 import b64decode
from binascii import Error
from struct import unpack_from
from zlib import crc32

MAX_PNG_BYTES = 2 * 1024 * 1024
MAX_PNG_BASE64 = 4 * ((MAX_PNG_BYTES + 2) // 3)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def validate_png(encoded: str) -> None:
    if len(encoded) > MAX_PNG_BASE64:
        raise ValueError("PNG too large")
    try:
        image = memoryview(b64decode(encoded, validate=True))
    except (Error, ValueError) as error:
        raise ValueError("Invalid PNG encoding") from error
    if len(image) > MAX_PNG_BYTES or image[:8] != PNG_SIGNATURE:
        raise ValueError("Invalid PNG")

    offset = 8
    has_pixels = False
    for index in range(1024):
        if offset + 12 > len(image):
            break
        length, kind = unpack_from(">I4s", image, offset)
        end = offset + 12 + length
        if end > len(image) or crc32(image[offset + 4:end - 4]) != unpack_from(">I", image, end - 4)[0]:
            raise ValueError("Invalid PNG chunk")
        if index == 0:
            if kind != b"IHDR" or length != 13:
                raise ValueError("Invalid PNG header")
            width, height = unpack_from(">II", image, offset + 8)
            if not (1 <= width <= 2048 and 1 <= height <= 2048):
                raise ValueError("PNG resolution exceeds limit")
        elif kind in (b"IHDR", b"acTL", b"fcTL", b"fdAT"):
            raise ValueError("Animated or invalid PNG")
        if kind == b"IDAT" and length:
            has_pixels = True
        if kind == b"IEND" and length == 0 and has_pixels and end == len(image):
            return
        offset = end
    raise ValueError("Incomplete PNG")
