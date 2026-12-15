"""Bounded PNG input for the local vision provider."""

from base64 import b64decode
from binascii import Error
from struct import unpack_from
from zlib import crc32

MAX_ATTACHMENT_BYTES = 2 * 1024 * 1024
MAX_ATTACHMENT_BASE64 = 4 * ((MAX_ATTACHMENT_BYTES + 2) // 3)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def decode_attachment(encoded: str, *, max_bytes=MAX_ATTACHMENT_BYTES) -> bytes:
    if max_bytes not in (MAX_ATTACHMENT_BYTES, 8 * 1024 * 1024):
        raise ValueError("Invalid attachment budget")
    if len(encoded) > 4 * ((max_bytes + 2) // 3):
        raise ValueError("Attachment too large")
    try:
        data = b64decode(encoded, validate=True)
    except (Error, ValueError) as error:
        raise ValueError("Invalid attachment encoding") from error
    if not data or len(data) > max_bytes:
        raise ValueError("Invalid attachment size")
    return data


def validate_png(data: bytes) -> None:
    image = memoryview(data)
    if image[:8] != PNG_SIGNATURE:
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


def validate_jpeg(data: bytes) -> None:
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValueError("Invalid JPEG markers")
    offset = 2
    dimensions_found = False
    for _ in range(1024):
        if offset + 4 > len(data) or data[offset] != 0xff:
            break
        while offset < len(data) and data[offset] == 0xff:
            offset += 1
        if offset + 3 > len(data):
            break
        marker = data[offset]
        length = int.from_bytes(data[offset + 1:offset + 3], "big")
        end = offset + 1 + length
        if length < 2 or end >= len(data):
            break
        if marker in (0xc0, 0xc1, 0xc2):
            if length < 8 or dimensions_found:
                break
            height, width = unpack_from(">HH", data, offset + 4)
            if not (1 <= width <= 2048 and 1 <= height <= 2048):
                raise ValueError("JPEG resolution exceeds limit")
            dimensions_found = True
        elif marker == 0xda and dimensions_found:
            return
        offset = end
    raise ValueError("Invalid or unsupported JPEG")
