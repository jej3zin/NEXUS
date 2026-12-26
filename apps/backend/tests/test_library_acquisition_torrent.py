from dataclasses import replace
from hashlib import sha1, sha256
import os
from pathlib import Path
import socket
import sqlite3
from struct import pack
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_torrent as bt
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_queue as queue
from nexus.library_acquisition_state import Event, State
from nexus.library_quarantine_worker import WorkerBusy, worker_lease

BODY = bytes(range(256))*260 + b"tail"
PIECE = 32768
PEER = b"fixture-peer-0000001"
ID = "a"*32
STOP = lambda: False


def string(value):
    return str(len(value)).encode() + b":" + value


def torrent(paths=None):
    if paths is None:
        record = b"6:lengthi%de" % len(BODY)
    else:
        record = b"5:filesl"
        for path, size in paths:
            record += b"d6:lengthi%de4:pathl" % size + b"".join(map(string, path)) + b"ee"
        record += b"e"
    pieces = b"".join(sha1(BODY[i:i+PIECE]).digest() for i in range(0, len(BODY), PIECE))
    return (b"d4:infod"+record+b"4:name4:test12:piece lengthi32768e6:pieces"
            + string(pieces)+b"ee")


class TorrentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.guardian = RuntimeGuardian(root/"guardian.sqlite",
            Policy(allowed=frozenset({gates.ENQUEUE, bt.QUALIFY, "guardian.stop"})))
        folder = root/"jobs"
        folder.mkdir(mode=0o700)
        self.fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.db = sqlite3.connect(folder/"jobs.sqlite", timeout=.15)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        self.fixture = bt.Fixture(torrent(), sha256(BODY).hexdigest(), PEER, len(BODY), 1)
        self.client, self.server = socket.socketpair()
        self.addCleanup(self.client.close)
        self.addCleanup(self.server.close)
        self.server.settimeout(2)

    def start(self):
        f = self.fixture
        gates.guarded_enqueue(self.guardian, self.db, ID, queue.Protocol.BITTORRENT,
            f.source_digest, f.policy_digest, f.max_bytes, cancelled=STOP)
        self.db.execute("BEGIN IMMEDIATE")
        queue.apply_event(self.db, ID, 0, Event.START)
        self.db.commit()

    def fetch(self, **opts):
        args = dict(fixture=self.fixture, peer=self.client, cancelled=STOP)
        args.update(opts)
        return bt.guarded_fetch_fixture(self.guardian, self.db, self.fd, ID, 1, **args)

    def greeting(self):
        return (b"\x13BitTorrent protocol"+bytes(8)+
                sha1(self.fixture.metainfo[7:-1]).digest()+PEER)

    def exchange(self, prefix=b""):
        self.start()
        errors = []
        def simulate():
            try:
                def read(n):
                    return self.server.recv(n, socket.MSG_WAITALL)
                handshake = read(68)
                self.assertEqual(len(handshake), 68)
                self.assertEqual(handshake[:48], self.greeting()[:48])
                self.server.sendall(self.greeting()+pack(">IB", 1, 1))
                self.assertEqual(read(5), pack(">IB", 1, 2))
                for pos in range(len(prefix), len(BODY), 16384):
                    part = BODY[pos:pos+16384]
                    idx, offset = divmod(pos, PIECE)
                    self.assertEqual(read(17), pack(">IBIII", 13, 6, idx, offset, len(part)))
                    self.server.sendall(pack(">IBII", 9+len(part), 7, idx, offset)+part)
            except BaseException as exc:
                errors.append(exc)
                self.server.close()
        thread = Thread(target=simulate)
        thread.start()
        try:
            result = self.fetch(prefix=prefix)
        finally:
            thread.join(3)
            self.assertFalse(thread.is_alive())
            if errors:
                raise errors[0]
        self.assertEqual(result.data, BODY)
        self.no_send()
        self.assertEqual(queue._get(self.db, ID).state, State.TRANSFERRING)
        self.assertTrue(self.guardian.audit(action=bt.QUALIFY))
        return result

    def no_send(self):
        self.server.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.server.recv(1)

    def test_single_file(self):
        result = self.exchange()
        self.assertEqual(result.pieces_received, 3)
        self.assertEqual(result.file_sha256, (self.fixture.expected_sha256,))

    def test_multi_file_cross_piece(self):
        paths = [([b"sub", b"first"], 19), ([b"b"], len(BODY)-19)]
        self.fixture = replace(self.fixture, metainfo=torrent(paths))
        self.assertEqual(self.exchange().file_sha256,
            tuple(sha256(data).hexdigest() for data in (BODY[:19], BODY[19:])))

    def test_resume_validated_prefix(self):
        self.assertEqual(self.exchange(BODY[:PIECE]).pieces_received, 2)

    def test_corrupt_partial_never_requests(self):
        self.start()
        for prefix in (BODY[:1], b"x"*PIECE, BODY):
            with self.assertRaises(ValueError):
                self.fetch(prefix=prefix)
        self.no_send()

    def test_reject_unsafe_paths_and_aliases(self):
        for path in ([b".."], [b"/file"], [b"a\\b"], [], [b"a"]*9, [b"a", b"."]):
            with self.assertRaises(ValueError):
                bt.parse_fixture(torrent([(path, len(BODY))]))
        for second in ([b"A"], [b"a", b"b"]):
            with self.assertRaises(ValueError):
                bt.parse_fixture(torrent([([b"a"], 7), (second, len(BODY)-7)]))

    def test_strict_envelope(self):
        raw = torrent()
        for invalid in (raw[:-1], raw+b"e", raw.replace(b"i32768e", b"i032768e"),
                        raw.replace(b"i32768e", b"i16384e"), raw.replace(b"4:info", b"8:announce1:x4:info"),
                        raw[:-1]+b"8:url-list1:xe", b"x"*32769, raw.replace(b"4:test", b"4:../x")):
            with self.assertRaises(ValueError):
                bt.parse_fixture(invalid)

    def test_final_sha_required(self):
        self.fixture = replace(self.fixture, expected_sha256="0"*64)
        with self.assertRaisesRegex(ValueError, "artifact digest"):
            self.exchange()

    def test_piece_hash_mismatch(self):
        self.start()
        self.server.sendall(self.greeting()+pack(">IB", 1, 1)+b"".join(
            pack(">IBII", 16393, 7, 0, offset)+b"x"*16384 for offset in (0,16384)))
        with self.assertRaisesRegex(ValueError, "piece mismatch"):
            self.fetch()

    def test_unknown_peer(self):
        self.start()
        self.server.sendall(self.greeting()[:-1]+b"z")
        with self.assertRaisesRegex(ValueError, "peer"):
            self.fetch()

    def test_upload_request_rejected(self):
        self.start()
        self.server.sendall(self.greeting()+pack(">IBIII", 13, 6, 0, 0, 100))
        with self.assertRaises(ValueError):
            self.fetch()
        self.assertEqual(len(self.server.recv(1024)), 73)
        self.no_send()

    def test_excessive_frame_rejected_before_body(self):
        self.start()
        self.server.sendall(self.greeting()+pack(">IB", 1, 1)+pack(">IBII", 2**32-1, 7, 0, 0))
        with self.assertRaisesRegex(ValueError, "frame"):
            self.fetch()

    def test_denied_and_policy_mismatch(self):
        self.start()
        with self.assertRaises(PermissionError):
            self.fetch(fixture=replace(self.fixture, timeout_seconds=2))
        self.guardian.policy = Policy()
        with self.assertRaises(PermissionError):
            self.fetch()
        self.no_send()

    def test_no_internet_socket(self):
        self.start()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
            with self.assertRaises(ValueError):
                self.fetch(peer=other)

    def test_worker_busy_and_cancel(self):
        self.start()
        with worker_lease(self.fd), self.assertRaises(WorkerBusy):
            self.fetch()
        with self.assertRaises(InterruptedError):
            self.fetch(cancelled=lambda: True)
        self.no_send()

    def test_deadline_releases_worker(self):
        self.start()
        with self.assertRaises(TimeoutError):
            self.fetch()
        with worker_lease(self.fd):
            pass

    def test_revoke_waiting_peer(self):
        self.start()
        def stop():
            self.server.recv(68)
            self.guardian.set_stopped(True)
        thread = Thread(target=stop)
        thread.start()
        try:
            with self.assertRaises(InterruptedError):
                self.fetch()
        finally:
            thread.join(3)
        self.assertTrue(self.guardian.status()["stopped"])
        self.assertEqual(queue._get(self.db, ID).revision, 1)
