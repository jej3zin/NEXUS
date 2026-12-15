from base64 import b64encode
from random import Random
from struct import pack
from zlib import compress, crc32

import pytest
from nexus.vision_input import decode_attachment, validate_png, PNG_SIGNATURE


def chunk(kind, data):
    return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))


def png(width, height):
    rng = Random(42)
    raw = b"".join(b"\0" + rng.randbytes(width*3) for _ in range(height))
    return (PNG_SIGNATURE + chunk(b"IHDR", pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", compress(raw, 1)) + chunk(b"IEND", b""))


def test_real_png_above_legacy_limit(tmp_path):
    data = png(2048, 1024)
    assert 3*1024**2 < len(data) < 8*1024**2
    path = tmp_path/"image.png"
    path.write_bytes(data)
    encoded = b64encode(path.read_bytes()).decode("ascii")
    with pytest.raises(ValueError):
        decode_attachment(encoded)
    assert decode_attachment(encoded, max_bytes=8*1024**2) == data
    validate_png(data)


def test_oversized_resolution_and_corrupt_png():
    with pytest.raises(ValueError, match="resolution"):
        validate_png(png(2049, 1))
    data = png(64, 64)
    with pytest.raises(ValueError):
        validate_png(data[:-1])
    damaged = bytearray(data)
    damaged[45] ^= 1
    with pytest.raises(ValueError):
        validate_png(bytes(damaged))
