"""Real anonymous socket pairs, SQLite and Guardian; no external network."""
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
from struct import pack, unpack
from tempfile import TemporaryDirectory
from time import monotonic, time
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_seeding_fixture as fixture
from nexus import library_seeding_guardian as gates
from nexus import library_seeding_queue as queue
from nexus.library_quarantine_worker import worker_lease, WorkerBusy
from nexus.library_seeding_state import State, Event
from nexus.library_acquisition_torrent import BLOCK, parse_fixture

ID = "b"*32
PEER = b"-NX1250-TEST-RECV123"
HEADER = b"\x13BitTorrent protocol" + bytes(8)
STOP = lambda: False
ALLOWED = frozenset({gates.PLAN, gates.READ, gates.CONTROL, fixture.QUALIFY, fixture.RECOVER_FIXTURE,
                     "guardian.stop", "guardian.resume"})
APPROVALS = frozenset({gates.REDISTRIBUTION, fixture.UPLOAD, "network.external"})
DATA = fixture.fixture_bytes()
MANIFEST = parse_fixture(fixture.fixture_metainfo())
PREFIX_BYTES = 68 + 6 + 5
FIRST_PAYLOAD = PREFIX_BYTES + 13


class UploadTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.directory = self.root / "queue"
        self.directory.mkdir(mode=0o700)
        self.db = sqlite3.connect(self.directory / "seeding.sqlite", timeout=.1)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        self.fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.guardian = self.guard("guardian.sqlite")
        self.intent = fixture.fixture_intent(ID, PEER, max_upload_bytes=len(DATA),
            max_rate_bytes_per_sec=256*1024, max_runtime_seconds=5,
            expires_at=int(time())+300)

    def guard(self, name, allowed=ALLOWED, approvals=APPROVALS):
        return RuntimeGuardian(self.root / name, Policy(allowed, approvals))

    def enqueue(self, intent=None):
        self.intent = intent or self.intent
        return gates.guarded_enqueue(self.guardian, self.db, self.intent,
            approval=self.guardian.approve(gates.REDISTRIBUTION, self.intent.scope()),
            cancelled=STOP)

    def pair(self, peer_id=PEER):
        server, reader = socket.socketpair()
        self.addCleanup(server.close)
        self.addCleanup(reader.close)
        reader.settimeout(2)
        return fixture.Attempt(peer_id, server), reader

    def approval(self, attempt, *, guardian=None, revision=0):
        guardian = guardian or self.guardian
        return guardian.approve(fixture.UPLOAD, fixture.approval_scope(self.intent, revision, attempt))

    def upload(self, attempt, approval, *, guardian=None, cancelled=STOP,
               revision=0, fd=None):
        try:
            return fixture.guarded_upload_fixture(guardian or self.guardian, self.db,
                self.fd if fd is None else fd, ID, revision, attempt=attempt,
                approval=approval, cancelled=cancelled)
        finally:
            self.assertEqual(attempt.peer.fileno(), -1)

    def requests(self, reader, *, peer_id=PEER, info_hash=MANIFEST.info_hash,
                 first=None, count=3, interest=pack(">IB",1,2), reserved=bytes(8)):
        messages = [HEADER[:20]+reserved+info_hash+peer_id, interest]
        for index in range(count):
            size = min(BLOCK,len(DATA)-index*BLOCK)
            messages.append(first if index == 0 and first is not None
                            else pack(">IBIII",13,6,index,0,size))
        reader.sendall(b"".join(messages))

    @staticmethod
    def drain(reader):
        data = bytearray()
        while True:
            try:
                block = reader.recv(65536)
            except ConnectionResetError:
                # Rejecting unread malformed requests may reset the stream.
                break
            if not block:
                break
            data.extend(block)
        return bytes(data)

    def decode(self, wire):
        self.assertEqual(wire[:48], HEADER+MANIFEST.info_hash)
        self.assertEqual(len(wire[:68]), 68)
        self.assertNotEqual(wire[48:68], PEER)
        self.assertEqual(wire[68:PREFIX_BYTES], pack(">IBB",2,5,224)+pack(">IB",1,1))
        pos = PREFIX_BYTES
        data = bytearray()
        for index, expected in enumerate(MANIFEST.hashes):
            length, kind, received_index, offset = unpack(">IBII",wire[pos:pos+13])
            self.assertEqual((kind,received_index,offset),(7,index,0))
            piece = wire[pos+13:pos+4+length]
            self.assertEqual(len(piece), min(BLOCK,len(DATA)-index*BLOCK))
            self.assertEqual(hashlib.sha1(piece).digest(),expected)
            data.extend(piece)
            pos += 4+length
        self.assertEqual(pos,len(wire))
        return bytes(data)

    def test_positive_exact_payload_rate_audit_and_no_state_promotion(self):
        self.enqueue()
        before = self.db.execute("SELECT * FROM seeding_plans").fetchall()
        attempt, reader = self.pair()
        attempt.peer.settimeout(8)
        self.requests(reader)
        result = self.upload(attempt, self.approval(attempt))
        received = self.decode(self.drain(reader))
        self.assertEqual(received, DATA)
        self.assertEqual(result.sha256, hashlib.sha256(received).hexdigest())
        self.assertEqual((result.payload_bytes,result.pieces,result.revision),
                         (len(DATA),3,0))
        self.assertGreaterEqual(result.elapsed_seconds, len(DATA)/self.intent.max_rate_bytes_per_sec)
        self.assertLess(result.elapsed_seconds,self.intent.max_runtime_seconds)
        self.assertFalse(result.production_qualified)
        self.assertEqual(before,self.db.execute("SELECT * FROM seeding_plans").fetchall())
        self.assertEqual(self.db.execute("SELECT count(*) FROM seeding_history").fetchone()[0],0)
        summary = fixture.guarded_fixture_account(self.guardian,self.db,ID,cancelled=STOP)
        self.assertEqual((summary.charged,summary.confirmed,summary.active,summary.remaining),
                         (len(DATA),len(DATA),0,0))
        self.assertEqual(queue._get(self.db,ID).state,State.PROPOSED)
        self.assertTrue(self.guardian.audit(action=fixture.UPLOAD,decision="allow"))
        with worker_lease(self.fd):
            pass

    def test_no_upload_without_exact_new_approval(self):
        self.enqueue()
        for mode in ("empty","invented","plan","network","wrong-revision","other-attempt"):
            with self.subTest(mode=mode):
                attempt, reader = self.pair()
                self.requests(reader)
                if mode == "empty":
                    token = ""
                elif mode == "invented":
                    token = "invented"
                elif mode == "plan":
                    token = self.guardian.approve(gates.REDISTRIBUTION,self.intent.scope())
                elif mode == "network":
                    token = self.guardian.approve("network.external",fixture.approval_scope(self.intent,0,attempt))
                elif mode == "wrong-revision":
                    token = self.approval(attempt,revision=1)
                else:
                    # Same endpoint and peer ID but different attempt nonce.
                    other = fixture.Attempt(PEER,attempt.peer)
                    token = self.approval(other)
                    self.assertNotEqual(fixture.approval_scope(self.intent,0,other),
                                        fixture.approval_scope(self.intent,0,attempt))
                with self.assertRaises(PermissionError):
                    self.upload(attempt,token)
                self.assertEqual(self.drain(reader),b"")

    def test_one_use_token_after_rejected_peer(self):
        self.enqueue()
        attempt, reader = self.pair()
        token = self.approval(attempt)
        self.requests(reader,peer_id=b"x"*20)
        with self.assertRaises(PermissionError):
            self.upload(attempt,token)
        self.assertEqual(self.drain(reader),b"")
        self.assertNotIn(token,self.guardian.approvals)
        other, receiver = self.pair()
        self.requests(receiver)
        with self.assertRaises(PermissionError):
            self.upload(other,token)
        self.assertEqual(self.drain(receiver),b"")

    def test_independent_read_qualification_and_explicit_approval_policy(self):
        self.enqueue()
        policies = [(ALLOWED-{gates.READ},APPROVALS),
                    (ALLOWED-{fixture.QUALIFY},APPROVALS),
                    (ALLOWED|{fixture.UPLOAD},APPROVALS-{fixture.UPLOAD}),
                    (ALLOWED,APPROVALS-{fixture.UPLOAD})]
        for i,(allowed,approvals) in enumerate(policies):
            with self.subTest(policy=i):
                guardian = self.guard(f"other-{i}.sqlite",allowed,approvals)
                attempt, reader = self.pair()
                self.requests(reader)
                token = self.approval(attempt,guardian=guardian) if fixture.UPLOAD in approvals else "invented"
                with self.assertRaises(PermissionError):
                    self.upload(attempt,token,guardian=guardian)
                self.assertEqual(self.drain(reader),b"")

    def test_wrong_peer_hash_flags_or_interest_zero_bytes(self):
        self.enqueue()
        for bad in (dict(peer_id=b"x"*20),dict(info_hash=b"x"*20),
                    dict(reserved=b"\0"*7+b"\1"),dict(interest=pack(">IB",1,0))):
            with self.subTest(bad=bad):
                attempt, reader = self.pair()
                self.requests(reader,**bad)
                with self.assertRaises(PermissionError):
                    self.upload(attempt,self.approval(attempt))
                self.assertEqual(self.drain(reader),b"")

    def test_wrong_range_control_frame_or_oversize_request_no_payload(self):
        self.enqueue()
        requests = (pack(">IBIII",13,6,1,0,BLOCK),pack(">IBIII",13,6,0,1,BLOCK),
                    pack(">IBIII",13,6,0,0,BLOCK+1),pack(">IBIII",13,7,0,0,BLOCK),
                    pack(">I",2**32-1),pack(">IB",1,3))
        for wrong in requests:
            with self.subTest(wrong=wrong):
                attempt, reader = self.pair()
                self.requests(reader,first=wrong,count=1)
                with self.assertRaises(PermissionError):
                    self.upload(attempt,self.approval(attempt))
                self.assertEqual(len(self.drain(reader)),PREFIX_BYTES)

    def test_duplicate_piece_never_resends_payload(self):
        self.enqueue()
        attempt, reader = self.pair()
        self.requests(reader,count=1)
        reader.sendall(pack(">IBIII",13,6,0,0,BLOCK))
        with self.assertRaises(PermissionError):
            self.upload(attempt,self.approval(attempt))
        wire = self.drain(reader)
        self.assertEqual(wire[FIRST_PAYLOAD:],DATA[:BLOCK])
        self.assertEqual(len(wire),FIRST_PAYLOAD+BLOCK)

    def test_budget_preflight_zero_bytes(self):
        self.enqueue(replace(self.intent,max_upload_bytes=len(DATA)-1))
        attempt, reader = self.pair()
        self.requests(reader)
        with self.assertRaises(PermissionError):
            self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.drain(reader),b"")

    def test_impossible_rate_deadline_rejected_before_response(self):
        self.enqueue(replace(self.intent,max_rate_bytes_per_sec=1024,max_runtime_seconds=1))
        attempt, reader = self.pair()
        self.requests(reader)
        with self.assertRaises(PermissionError):
            self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.drain(reader),b"")

    def test_exact_content_and_fixture_rights_reference_required(self):
        self.enqueue(replace(self.intent,rights_digest="1"*64))
        attempt, reader = self.pair()
        self.requests(reader)
        with self.assertRaises(PermissionError):
            self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.drain(reader),b"")

    def test_stale_plan_and_busy_lease_refuse_before_transfer(self):
        self.enqueue()
        attempt, reader = self.pair()
        self.requests(reader)
        with worker_lease(self.fd):
            with self.assertRaises(WorkerBusy):
                self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.drain(reader),b"")
        attempt, reader = self.pair()
        token = self.approval(attempt)
        self.requests(reader)
        gates.guarded_control(self.guardian,self.db,ID,0,Event.PAUSE,cancelled=STOP)
        with self.assertRaises(PermissionError):
            self.upload(attempt,token)
        self.assertEqual(self.drain(reader),b"")

    def test_cancel_before_start_and_deadline_on_silent_peer(self):
        self.enqueue(replace(self.intent,max_runtime_seconds=1))
        attempt,reader = self.pair()
        self.requests(reader)
        with self.assertRaises(InterruptedError):
            self.upload(attempt,self.approval(attempt),cancelled=lambda:True)
        self.assertEqual(self.drain(reader),b"")
        attempt,reader = self.pair()
        start = monotonic()
        with self.assertRaises(InterruptedError):
            self.upload(attempt,self.approval(attempt))
        self.assertLess(monotonic()-start,3)
        self.assertEqual(self.drain(reader),b"")
        with worker_lease(self.fd):
            pass

    def test_revocation_or_pause_after_first_chunk_prevents_more_payload(self):
        self.enqueue(replace(self.intent,max_upload_bytes=2*len(DATA)))
        for mode in ("revoke","pause"):
            with self.subTest(mode=mode):
                attempt,reader = self.pair()
                self.requests(reader)
                changed = False
                original_sleep = fixture.sleep
                def interrupt(seconds):
                    nonlocal changed
                    try:
                        observed = reader.recv(65536,socket.MSG_PEEK|socket.MSG_DONTWAIT)
                    except BlockingIOError:
                        observed = b""
                    if not changed and len(observed) > FIRST_PAYLOAD:
                        changed = True
                        if mode == "revoke":
                            self.guardian.set_stopped(True)
                        else:
                            gates.guarded_control(self.guardian,self.db,ID,0,Event.PAUSE,cancelled=STOP)
                    original_sleep(seconds)
                with patch.object(fixture,"sleep",side_effect=interrupt):
                    with self.assertRaises((PermissionError,InterruptedError)):
                        self.upload(attempt,self.approval(attempt))
                wire = self.drain(reader)
                self.assertTrue(changed)
                self.assertEqual(wire[FIRST_PAYLOAD:],DATA[:fixture._CHUNK])
                if mode == "revoke":
                    self.guardian.set_stopped(False)
                    self.assertEqual(queue._get(self.db,ID).state,State.PROPOSED)
                    summary = fixture.guarded_fixture_account(self.guardian,self.db,ID,cancelled=STOP)
                    self.assertEqual((summary.charged,summary.confirmed),(BLOCK,fixture._CHUNK))
                    fixture.guarded_recover_fixture(self.guardian,self.db,self.fd,ID,0,
                                                    summary.active_key,cancelled=STOP)
                else:
                    self.assertEqual(queue._get(self.db,ID).state,State.PAUSED)
                with worker_lease(self.fd):
                    pass

    def test_blocked_receiver_deadline_and_lease_cleanup(self):
        self.enqueue(replace(self.intent,max_runtime_seconds=1))
        attempt,reader = self.pair()
        attempt.peer.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,16384)
        self.requests(reader)
        start = monotonic()
        with self.assertRaises(InterruptedError):
            self.upload(attempt,self.approval(attempt))
        self.assertLess(monotonic()-start,3)
        wire = self.drain(reader)
        self.assertGreater(len(wire),FIRST_PAYLOAD)
        self.assertLess(len(wire),PREFIX_BYTES+3*13+len(DATA))
        self.assertEqual(queue._get(self.db,ID).revision,0)
        with worker_lease(self.fd):
            pass

    def test_expired_token_and_plan_cannot_send(self):
        self.enqueue()
        attempt,reader = self.pair()
        self.requests(reader)
        with patch("nexus.guardian.monotonic",return_value=100):
            token = self.approval(attempt)
        with patch("nexus.guardian.monotonic",return_value=161):
            with self.assertRaises(PermissionError):
                self.upload(attempt,token)
        self.assertEqual(self.drain(reader),b"")
        attempt,reader = self.pair()
        self.requests(reader)
        token = self.approval(attempt)
        with patch.object(fixture,"time",return_value=self.intent.expires_at):
            with self.assertRaises(PermissionError):
                self.upload(attempt,token)
        self.assertEqual(self.drain(reader),b"")

    def test_expiry_during_transfer_stops_next_write(self):
        self.enqueue()
        attempt,reader = self.pair()
        self.requests(reader)
        now = self.intent.expires_at-1
        original_sleep = fixture.sleep
        def expire(seconds):
            nonlocal now
            try:
                observed = reader.recv(65536,socket.MSG_PEEK|socket.MSG_DONTWAIT)
            except BlockingIOError:
                observed = b""
            if len(observed) > FIRST_PAYLOAD:
                now = self.intent.expires_at
            original_sleep(seconds)
        with patch.object(fixture,"time",side_effect=lambda:now), patch.object(fixture,"sleep",side_effect=expire):
            with self.assertRaises(InterruptedError):
                self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.drain(reader)[FIRST_PAYLOAD:],DATA[:fixture._CHUNK])

    def account(self):
        return fixture.guarded_fixture_account(self.guardian,self.db,ID,cancelled=STOP)

    def recover(self,key,*,guardian=None,revision=0):
        return fixture.guarded_recover_fixture(guardian or self.guardian,self.db,self.fd,ID,
                    revision,key,cancelled=STOP)

    def test_completed_quota_survives_reopen_and_refuses_second_attempt(self):
        self.enqueue()
        attempt,reader = self.pair()
        self.requests(reader)
        self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.decode(self.drain(reader)),DATA)
        self.db.close()
        self.db = sqlite3.connect(self.directory/"seeding.sqlite",timeout=.1)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        self.assertEqual((self.account().charged,self.account().remaining),(len(DATA),0))
        attempt,reader = self.pair()
        self.requests(reader)
        with self.assertRaises(PermissionError):
            self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.drain(reader),b"")

    def test_recovery_keeps_charge_and_requires_fresh_approval(self):
        self.enqueue(replace(self.intent,max_upload_bytes=BLOCK+len(DATA)))
        attempt,reader = self.pair()
        self.requests(reader,count=1)
        reader.sendall(pack(">IBIII",13,6,0,0,BLOCK))
        token = self.approval(attempt)
        with self.assertRaises(PermissionError):
            self.upload(attempt,token)
        self.assertEqual(self.drain(reader)[FIRST_PAYLOAD:],DATA[:BLOCK])
        active = self.account()
        self.assertEqual((active.charged,active.confirmed,active.active),(BLOCK,BLOCK,1))
        attempt,reader = self.pair()
        self.requests(reader)
        with self.assertRaises(PermissionError):
            self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.drain(reader),b"")
        denied = self.guard("recover-denied.sqlite",ALLOWED-{fixture.RECOVER_FIXTURE})
        with self.assertRaises(PermissionError):
            self.recover(active.active_key,guardian=denied)
        with self.assertRaises(PermissionError):
            self.recover("0"*64)
        with self.assertRaises(PermissionError):
            self.recover(active.active_key,revision=1)
        with worker_lease(self.fd), self.assertRaises(WorkerBusy):
            self.recover(active.active_key)
        recovered = self.recover(active.active_key)
        self.assertEqual((recovered.charged,recovered.active,recovered.remaining),(BLOCK,0,len(DATA)))
        with self.assertRaises(PermissionError):
            self.recover(active.active_key)
        attempt,reader = self.pair()
        self.requests(reader)
        with self.assertRaises(PermissionError):
            self.upload(attempt,token)
        self.assertEqual(self.drain(reader),b"")
        attempt,reader = self.pair()
        self.requests(reader)
        self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.decode(self.drain(reader)),DATA)
        self.assertEqual((self.account().charged,self.account().confirmed,self.account().remaining),
                         (BLOCK+len(DATA),BLOCK+len(DATA),0))

    def test_crash_after_kernel_write_before_checkpoint_conservatively_charged(self):
        self.enqueue(replace(self.intent,max_upload_bytes=BLOCK+len(DATA)))
        source = """
import os, socket, sqlite3, sys
from pathlib import Path
from struct import pack
from nexus.guardian import RuntimeGuardian, Policy
from nexus import library_seeding_fixture as f
from nexus import library_seeding_guardian as g
from nexus import library_seeding_queue as q
root=Path(sys.argv[1])
db=sqlite3.connect(root/'queue'/'seeding.sqlite',timeout=.1)
fd=os.open(root/'queue',os.O_RDONLY|os.O_DIRECTORY)
guardian=RuntimeGuardian(root/'guardian.sqlite',Policy(frozenset({g.READ,f.QUALIFY}),
                                                frozenset({f.UPLOAD})))
server,reader=socket.socketpair()
peer_id=b'-NX1250-TEST-RECV123'
attempt=f.Attempt(peer_id,server)
p=q._get(db,'b'*32)
token=guardian.approve(f.UPLOAD,f.approval_scope(p.intent,0,attempt))
manifest=f.torrent.parse_fixture(f.fixture_metainfo())
reader.sendall(f._HEADER+manifest.info_hash+peer_id+pack('>IB',1,2)+pack('>IBIII',13,6,0,0,16384))
def crash(db,plan,key,offset,count):
    # Genuine kernel send already happened, but this transaction has not committed.
    observed=reader.recv(65536,socket.MSG_PEEK|socket.MSG_DONTWAIT)
    if offset==0 and count>0 and observed[92:92+count]==f.fixture_bytes()[:count]:
        os._exit(73)
    os._exit(74)
f.ledger.record=crash
f.guarded_upload_fixture(guardian,db,fd,p.intent.request_id,0,attempt=attempt,
                        approval=token,cancelled=lambda:False)
os._exit(75)
"""
        child = subprocess.run([sys.executable,"-c",source,str(self.root)],
                               capture_output=True,text=True,timeout=10)
        self.assertEqual(child.returncode,73,child.stderr)
        self.db.close()
        self.db = sqlite3.connect(self.directory/"seeding.sqlite",timeout=.1)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        a = self.account()
        self.assertEqual((a.charged,a.confirmed,a.active),(BLOCK,0,1))
        self.assertEqual(self.recover(a.active_key).remaining,len(DATA))
        attempt,reader = self.pair()
        self.requests(reader)
        self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.decode(self.drain(reader)),DATA)
        self.assertEqual((self.account().charged,self.account().confirmed,self.account().remaining),
                         (BLOCK+len(DATA),len(DATA),0))

    def test_v1_migration_preserves_metadata_but_never_invents_quota(self):
        self.enqueue()
        before = self.db.execute("SELECT * FROM seeding_plans").fetchall()
        # Exact prior schema, as if produced by R4. No historical accounting.
        self.db.execute("DROP TABLE main.seeding_fixture_attempts")
        self.db.execute("PRAGMA main.user_version=1")
        self.db.commit()
        queue.initialize(self.db)
        self.assertEqual(before,self.db.execute("SELECT * FROM seeding_plans").fetchall())
        a = self.account()
        self.assertEqual((a.charged,a.confirmed,a.active,a.remaining),(len(DATA),0,0,0))
        queue.initialize(self.db)
        self.assertEqual(a,self.account())
        attempt,reader = self.pair()
        self.requests(reader)
        with self.assertRaises(PermissionError):
            self.upload(attempt,self.approval(attempt))
        self.assertEqual(self.drain(reader),b"")

    def test_socket_type_and_db_directory_rejected(self):
        a,b = socket.socketpair(type=socket.SOCK_DGRAM)
        with a,b,self.assertRaises(ValueError):
            fixture.Attempt(PEER,a)
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as p:
            with self.assertRaises(ValueError):
                fixture.Attempt(PEER,p)
        self.enqueue()
        attempt,reader = self.pair()
        self.requests(reader)
        fd = os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            with self.assertRaises(PermissionError):
                self.upload(attempt,self.approval(attempt),fd=fd)
        finally:
            os.close(fd)
        self.assertEqual(self.drain(reader),b"")


if __name__ == "__main__":
    unittest.main()
