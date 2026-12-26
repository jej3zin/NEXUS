"""Experimental outbound wire validator, not a network sandbox."""
import struct

MAX_FRAME = 16393
HANDSHAKE = b"\x13BitTorrent protocol"

class WireRejected(ValueError):
    pass

class WireUploadRejected(WireRejected):
    """A structurally valid native fixture PIECE was refused in its entirety."""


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
                output.extend(self._validate_handshake(h))
                del self._buffer[:68]
                self._handshake = True
            while len(self._buffer) >= 4:
                size = struct.unpack_from(">I", self._buffer)[0]
                if size > MAX_FRAME:
                    raise WireRejected("frame size")
                if len(self._buffer) < size + 4:
                    break
                frame = bytes(self._buffer[:size+4])
                output.extend(self._validate_frame(frame, size))
                del self._buffer[:size+4]
            return bytes(output)
        except Exception:
            self._failed = True
            self._buffer.clear()
            raise

    def _validate_handshake(self, h):
        if h[:20] != HANDSHAKE or h[20:28] != bytes(8) or h[28:48] != self._hash:
            raise WireRejected("handshake")
        return h

    def _validate_frame(self, frame, size):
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
        return frame

    def finish(self):
        if self._failed or not self._handshake or self._buffer:
            self._failed = True
            self._buffer.clear()
            raise WireRejected("incomplete stream")
        self._failed = True


class NativeFixtureWire(DownloadOnlyWire):
    """Classic v1 synthetic-fixture profile, not a production transport.

    Remove known capability advertisements and valid availability/control
    messages rather than forwarding them. The trusted synthetic peer never
    advertises extensions. Unknown bits/messages, including PIECE, fail closed.
    """
    # BEP 4/5/6/10: LTEP, DHT, fast and NAT traversal advertisements.
    _CAPABILITIES = bytes((0, 0, 0, 0, 0, 0x10, 0, 0x0d))

    def __init__(self, info_hash, piece_lengths):
        super().__init__(info_hash)
        if (type(piece_lengths) is not tuple or not 1 <= len(piece_lengths) <= 64
                or any(type(n) is not int or not 1 <= n <= 16384
                       for n in piece_lengths)):
            raise ValueError("fixture piece lengths")
        self._pieces = piece_lengths

    def _validate_handshake(self, h):
        if any(bit & ~mask for bit, mask in zip(h[20:28], self._CAPABILITIES)):
            raise WireRejected("unknown native capability")
        return super()._validate_handshake(h[:20] + bytes(8) + h[28:])

    def _validate_frame(self, frame, size):
        if size:
            kind = frame[4]
            if kind == 7:
                if size < 10:
                    raise WireRejected("malformed native piece")
                index, offset = struct.unpack(">II", frame[5:13])
                length = size - 9
                if (index >= len(self._pieces)
                        or offset + length > self._pieces[index]):
                    raise WireRejected("malformed native piece range")
                raise WireUploadRejected("native PIECE payload forbidden")
            if kind == 1 and size == 1:  # Never unchoke the peer.
                return b""
            if kind == 4 and size == 5:
                if struct.unpack(">I", frame[5:])[0] >= len(self._pieces):
                    raise WireRejected("fixture have index")
                return b""
            if kind == 5:
                count = len(self._pieces)
                if size != 1 + (count + 7) // 8 or frame[-1] & ((1 << (-count % 8)) - 1):
                    raise WireRejected("fixture bitfield")
                return b""
            if kind in (6, 8) and size == 13:
                index, offset, length = struct.unpack(">III", frame[5:])
                if (index >= len(self._pieces)
                        or offset + length > self._pieces[index]):
                    raise WireRejected("fixture block range")
        return super()._validate_frame(frame, size)
