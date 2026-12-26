import struct
import unittest

from nexus.library_torrent_wire_policy import DownloadOnlyWire, WireRejected

HASH = bytes(range(20))
HELLO = b"\x13BitTorrent protocol" + bytes(8) + HASH + bytes(20)

def frame(kind, body=b""):
    return struct.pack(">I", len(body)+1) + bytes([kind]) + body

class WireTests(unittest.TestCase):
    def test_fragmentation(self):
        wire = DownloadOnlyWire(HASH)
        stream = HELLO + frame(2) + frame(6, struct.pack(">III", 0, 0, 16384))
        self.assertEqual(b"".join(wire.feed(bytes([b])) for b in stream), stream)
        wire.finish()

    def test_piece_rejected_at_every_split(self):
        packet = frame(7, bytes(8) + b"payload")
        for split in range(len(packet)):
            with self.subTest(split=split):
                wire = DownloadOnlyWire(HASH)
                wire.feed(HELLO)
                self.assertEqual(wire.feed(packet[:split]), b"")
                with self.assertRaises(WireRejected):
                    wire.feed(packet[split:])
                with self.assertRaises(WireRejected):
                    wire.feed(frame(2))

    def test_forbidden_messages(self):
        for kind in (1, 4, 5, 9, 13, 14, 15, 16, 17, 20, 255):
            wire = DownloadOnlyWire(HASH)
            wire.feed(HELLO)
            with self.assertRaises(WireRejected):
                wire.feed(frame(kind))

    def test_handshake_rejection(self):
        for offset in (0, 20, 28):
            wire = DownloadOnlyWire(HASH)
            bad = bytearray(HELLO)
            bad[offset] ^= 1
            with self.assertRaises(WireRejected):
                wire.feed(bytes(bad))

    def test_bad_lengths(self):
        for packet in (struct.pack(">I", 16394), frame(2,b"x"),
                       frame(6,struct.pack(">III",0,0,0)),
                       frame(8,struct.pack(">III",0,0,16385))):
            wire = DownloadOnlyWire(HASH)
            wire.feed(HELLO)
            with self.assertRaises(WireRejected):
                wire.feed(packet)

    def test_truncated(self):
        for stream in (HELLO[:67], HELLO + b"\x00"):
            wire = DownloadOnlyWire(HASH)
            wire.feed(stream)
            with self.assertRaises(WireRejected):
                wire.finish()

    def test_keepalive(self):
        wire = DownloadOnlyWire(HASH)
        self.assertEqual(wire.feed(HELLO + bytes(4)), HELLO + bytes(4))
        wire.finish()

    def test_batch_rejection(self):
        wire = DownloadOnlyWire(HASH)
        with self.assertRaises(WireRejected):
            wire.feed(HELLO + frame(2) + frame(7, bytes(9)))
        with self.assertRaises(WireRejected):
            wire.feed(HELLO)
