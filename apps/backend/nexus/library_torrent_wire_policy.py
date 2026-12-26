"""Experimental outbound wire validator, not a network sandbox."""
import struct

MAX_FRAME = 16393
HANDSHAKE = b"\x13BitTorrent protocol"

class WireRejected(ValueError):
    pass

class DownloadOnlyWire:
    """Validate complete frames before forwarding; discard instance on rejection."""
    def __init__(self, info_hash: bytes):
        if type(info_hash) is not bytes or len(info_hash) != 20:
            raise ValueError("info hash")
        self._hash = info_hash
        self._buffer = bytearray()
        self._handshake = False
        self._failed = False

    def feed(self, chunk: bytes) -> bytes:
        if self._failed:
            raise WireRejected("closed")
        try:
            if type(chunk) is not bytes or len(chunk) > MAX_FRAME + 4:
                raise WireRejected("chunk")
            self._buffer.extend(chunk)
            output = bytearray()
            if not self._handshake:
                if len(self._buffer) < 68:
                    return b""
                h = bytes(self._buffer[:68])
                if h[:20] != HANDSHAKE or h[20:28] != bytes(8) or h[28:48] != self._hash:
                    raise WireRejected("handshake")
                output.extend(h)
                del self._buffer[:68]
                self._handshake = True
            while len(self._buffer) >= 4:
                size = struct.unpack_from(">I", self._buffer)[0]
                if size > MAX_FRAME:
                    raise WireRejected("frame size")
                if len(self._buffer) < size + 4:
                    break
                frame = bytes(self._buffer[:size+4])
                if size:
                    kind = frame[4]
                    # No PIECE, HAVE, BITFIELD, extensions or unknown messages.
                    if not ((kind in (0, 2, 3) and size == 1)
                            or (kind in (6, 8) and size == 13)):
                        raise WireRejected("message forbidden")
                    if kind in (6, 8):
                        _, _, length = struct.unpack(">III", frame[5:])
                        if not 1 <= length <= 16384:
                            raise WireRejected("block length")
                output.extend(frame)
                del self._buffer[:size+4]
            return bytes(output)
        except Exception:
            self._failed = True
            self._buffer.clear()
            raise

    def finish(self):
        if self._failed or not self._handshake or self._buffer:
            self._failed = True
            self._buffer.clear()
            raise WireRejected("incomplete stream")
        self._failed = True
