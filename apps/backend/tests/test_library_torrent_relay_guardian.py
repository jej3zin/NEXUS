import contextlib
import os
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from nexus import library_torrent_relay_guardian as gate
from nexus.library_quarantine_worker import worker_lease, WorkerBusy

class GuardianFixture:
    def __init__(self):
        self.lock = threading.RLock()
        self.epoch = 0
        self.allowed = True
    def require(self, action):
        if not self.allowed or action != gate.QUALIFY:
            raise PermissionError("denied")
    def status(self):
        return {"stopped": not self.allowed}
    @contextlib.contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            if epoch != self.epoch:
                raise PermissionError("revoked")
            for action in actions:
                self.require(action)
            yield

class GateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fd = os.open(tmp.name, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.a, self.engine = socket.socketpair()
        self.b, self.peer = socket.socketpair()
        for s in (self.a, self.engine, self.b, self.peer):
            self.addCleanup(s.close)
        self.g = GuardianFixture()

    def run_gate(self):
        gate.guarded_relay(self.g, self.fd, self.engine, self.peer,
                           info_hash=bytes(20), cancelled=lambda: False)

    def test_denied(self):
        self.g.allowed = False
        with patch.object(gate, "relay") as transport:
            with self.assertRaises(PermissionError):
                self.run_gate()
            transport.assert_not_called()
        self.assertEqual(self.engine.fileno(), -1)
        self.assertEqual(self.peer.fileno(), -1)

    def test_revocation(self):
        def transport(*args, **kwargs):
            self.assertFalse(kwargs["cancelled"]())
            with self.g.lock:
                self.g.epoch += 1
            self.assertTrue(kwargs["cancelled"]())
        with patch.object(gate, "relay", side_effect=transport):
            with self.assertRaises(PermissionError):
                self.run_gate()
        self.assertEqual(self.engine.fileno(), -1)

    def test_busy(self):
        with worker_lease(self.fd):
            with patch.object(gate, "relay") as transport:
                with self.assertRaises(WorkerBusy):
                    self.run_gate()
                transport.assert_not_called()
        self.assertEqual(self.peer.fileno(), -1)

    def test_allowed(self):
        with patch.object(gate, "relay") as transport:
            self.run_gate()
            transport.assert_called_once()
        self.assertEqual(self.engine.fileno(), -1)
        self.assertEqual(self.peer.fileno(), -1)
