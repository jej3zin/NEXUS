"""Job-bound synthetic native wire path; actual libtorrent qualified separately."""
from contextlib import contextmanager, redirect_stdout
from dataclasses import replace
import hashlib
import json
import io
import os
from pathlib import Path
import signal
import socket
import sqlite3
import struct
import sys
from tempfile import TemporaryDirectory
import threading
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_handoff as handoff
from nexus import library_acquisition_native_job as native
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_storage as storage
from nexus import library_acquisition_torrent as torrent
from nexus.library_acquisition_state import Event, State
from nexus.library_quarantine_stage import initialize_objects
from nexus.library_quarantine_store import initialize
from nexus.library_quarantine_worker import worker_lease, WorkerBusy
from nexus.library_torrent_wire_policy import HANDSHAKE, WireRejected

SCRIPTS = Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import qualify_library_torrent_isolation as isolation
import qualify_library_torrent_job as job_harness
from qualify_library_torrent_isolation import DATA, DIGEST, META, MANIFEST, PIECES
from qualify_library_torrent_relay import receive,packet
sys.path.remove(str(SCRIPTS))

ID="a"*32
UUID="fixture-volume"
PEER=b"-NX0001-"+b"0"*12
FIXTURE=torrent.Fixture(META,DIGEST,PEER,len(DATA),5)
STOP=lambda:False


class NativeJobTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.jobs,self.volume,self.partial,self.qroot,self.objects=[
            self.root/"jobs",self.root/"volume",self.root/"volume"/"partial",
            self.root/"qdb",self.root/"objects"]
        for path in (self.jobs,self.volume,self.partial,self.qroot,self.objects):
            path.mkdir(mode=0o700)
        self.db=sqlite3.connect(self.jobs/"jobs.sqlite",timeout=.15)
        self.qdb=sqlite3.connect(self.qroot/"objects.sqlite",timeout=.15)
        self.addCleanup(self.db.close)
        self.addCleanup(self.qdb.close)
        queue.initialize(self.db)
        initialize(self.qdb)
        initialize_objects(self.qdb)
        handoff.initialize_links(self.qdb)
        self.fd=os.open(self.jobs,os.O_RDONLY|os.O_DIRECTORY)
        self.qfd=os.open(self.objects,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
        self.addCleanup(os.close,self.qfd)
        self.guardian=self.guard({gates.ENQUEUE,gates.RECOVER,gates.CONTROL,*native.ACTIONS,
                                  "guardian.stop","guardian.resume"})
        self.fixture=FIXTURE
        self.calls=0

        @contextmanager
        def pin(uuid,mountpoint):
            if (uuid,mountpoint)!=(UUID,str(self.volume)):
                raise RuntimeError("Volume unavailable")
            fd=os.open(self.volume,os.O_RDONLY|os.O_DIRECTORY)
            try:
                yield fd
            finally:
                os.close(fd)
        for key,value in (("pin_volume",pin),
                          ("mount_id_matches",lambda fd,path:path==self.volume),
                          ("inspect_volume",lambda uuid,mp:{"status":"available"})):
            p=patch.object(storage,key,value)
            p.start()
            self.addCleanup(p.stop)

    def guard(self,actions):
        return RuntimeGuardian(self.root/"guardian.sqlite",Policy(allowed=frozenset(actions)))

    def enqueue(self):
        f=self.fixture
        gates.guarded_enqueue(self.guardian,self.db,ID,queue.Protocol.BITTORRENT,
            f.source_digest,f.policy_digest,f.max_bytes,cancelled=STOP)

    def job(self):
        return queue._get(self.db,ID)

    def count(self):
        return self.qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()[0]

    def options(self):
        return dict(uuid=UUID,mountpoint=str(self.volume),relative_dir="partial",
                    reserve_bytes=0,cancelled=STOP)

    def run_job(self, revision=0, **opts):
        kwargs=dict(fixture=self.fixture,run_worker=self.worker,**self.options())
        kwargs.update(opts)
        return native.guarded_native_job(self.guardian,self.db,self.fd,self.qdb,self.qfd,ID,revision,**kwargs)

    def assert_staged(self,result,revision=3):
        self.assertEqual(self.job().state,State.QUARANTINED)
        self.assertEqual(result.revision,revision)
        self.assertEqual(result.sha256,DIGEST)
        self.assertEqual(result.size,len(DATA))
        row=self.qdb.execute("""SELECT i.state,o.object_name FROM quarantine_items i
            JOIN quarantine_objects o ON o.item_id=i.id WHERE i.id=?""",(result.item_id,)).fetchone()
        self.assertEqual(row[0],"pending")
        self.assertEqual((self.objects/row[1]).read_bytes(),DATA)
        self.assertEqual((self.partial/(ID+".partial")).read_bytes(),DATA)
        self.assertEqual(self.count(),1)

    def assert_unpublished(self):
        self.assertIsNone(storage._read_checkpoint(self.db,ID))
        self.assertEqual(self.count(),0)
        self.assertEqual(self.job().state,State.TRANSFERRING)

    def worker(self, relay, stop, prefix, checkpoint, *, peer_id=PEER, corruption=False,
               duplicate=False, revoke=False, altered_output=False, save_before_revoke=False,
               request_retained=False, send_retained=False, after_piece=None):
        self.calls+=1
        first = len(prefix)//len(PIECES[0])
        self.received_indices=[]
        a,engine=socket.socketpair()
        b,peer=socket.socketpair()
        sockets=(a,b,engine,peer)
        errors=[]
        threads=[]
        a.settimeout(2)
        b.settimeout(2)

        def source():
            with b:
                self.assertEqual(receive(b,68)[:48],HANDSHAKE+bytes(8)+MANIFEST.info_hash)
                b.sendall(HANDSHAKE+bytes(8)+MANIFEST.info_hash+peer_id)
                b.sendall(packet(5,b"\xf0"))
                self.assertEqual(receive(b,5),packet(2))
                b.sendall(packet(1))
                for i in range(first,len(PIECES)):
                    part=PIECES[i]
                    self.assertEqual(receive(b,17),packet(6,struct.pack(">III",i,0,len(part))))
                    if send_retained and i==first:
                        b.sendall(packet(7,struct.pack(">II",0,0)+PIECES[0]))
                    body=bytes([part[0]^1])+part[1:] if corruption and i==0 else part
                    frame=packet(7,struct.pack(">II",i,0)+body)
                    b.sendall(frame)
                    if duplicate and i==0:
                        b.sendall(frame)
                self.assertIsNone(receive(b,4,eof=True))

        def start(fn):
            def go():
                try:
                    fn()
                except BaseException as exc:
                    errors.append(exc)
            t=threading.Thread(target=go,daemon=True)
            threads.append(t)
            t.start()
        start(source)
        start(lambda:relay(engine,peer))
        output=bytearray(prefix)
        engine_error=None
        try:
            a.sendall(HANDSHAKE+bytes(8)+MANIFEST.info_hash+bytes(20))
            self.assertEqual(receive(a,68),HANDSHAKE+bytes(8)+MANIFEST.info_hash+peer_id)
            self.assertEqual(receive(a,6),packet(5,b"\xf0"))
            a.sendall(packet(2))
            self.assertEqual(receive(a,5),packet(1))
            for i in range(first,len(PIECES)):
                part=PIECES[i]
                if request_retained and i==first:
                    a.sendall(packet(6,struct.pack(">III",0,0,len(PIECES[0]))))
                a.sendall(packet(6,struct.pack(">III",i,0,len(part))))
                self.assertEqual(receive(a,13),struct.pack(">IBII",9+len(part),7,i,0))
                output.extend(receive(a,len(part)))
                self.received_indices.append(i)
                if after_piece is not None:
                    after_piece(i,checkpoint)
                if revoke and i==first:
                    if save_before_revoke:
                        self.assertEqual(checkpoint(),len(output))
                    self.guardian.set_stopped(True)
                    self.assertTrue(stop())
                    break
            a.shutdown(socket.SHUT_WR)
            self.assertIsNone(receive(a,1,eof=True))
        except BaseException as exc:
            engine_error=exc
        finally:
            # Closing the engine gives the relay a clean EOF on success; on
            # failure, close all endpoints and join before returning.
            a.close()
            for t in threads:
                t.join(2)
            for s in sockets:
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                s.close()
            for t in threads:
                t.join(2)
        self.assertFalse(any(t.is_alive() for t in threads))
        for error in errors:
            if isinstance(error,(WireRejected,InterruptedError)):
                raise error
        if engine_error is not None:
            raise engine_error
        if errors:
            raise errors[0]
        return b"X"+bytes(output[1:]) if altered_output else bytes(output)

    def test_exact_relay_checkpoint_quarantine_and_independent_audit(self):
        self.enqueue()
        self.assert_staged(self.run_job())
        self.assertEqual(self.calls,1)
        for action in native.ACTIONS:
            self.assertTrue(self.guardian.audit(action=action,decision="allow"))
        with worker_lease(self.fd):
            pass

    def test_wrong_revision_source_and_permission_never_launch(self):
        self.enqueue()
        for kwargs in ({"revision":1},{"fixture":replace(FIXTURE,expected_sha256="0"*64)}):
            with self.assertRaises(PermissionError):
                self.run_job(**kwargs)
        for action in native.ACTIONS:
            with self.subTest(action=action):
                with patch.object(self,"guardian",self.guard(set(native.ACTIONS)-{action})):
                    with self.assertRaises(PermissionError):
                        self.run_job()
                    self.assertTrue(self.guardian.audit(action=action,decision="deny"))
                self.assertEqual(self.job().revision,0)
                self.assertIsNone(storage._read_checkpoint(self.db,ID))
                self.assertEqual(self.count(),0)
                self.assertFalse(tuple(self.partial.iterdir()))
                self.assertFalse(tuple(self.objects.iterdir()))
        self.assertEqual(self.calls,0)
        self.assertEqual(self.job().state,State.QUEUED)

    def test_approval_required_is_not_an_independent_native_grant(self):
        self.enqueue()
        for action in native.ACTIONS:
            with self.subTest(action=action):
                guardian=RuntimeGuardian(self.root/"guardian.sqlite",Policy(
                    allowed=frozenset(native.ACTIONS)-{action},
                    approval_required=frozenset({action})))
                guardian.approve(action,ID)
                with patch.object(self,"guardian",guardian):
                    with self.assertRaises(PermissionError):
                        self.run_job()
                self.assertTrue(guardian.audit(action=action,decision="approval_required"))
        self.assertEqual(self.calls,0)
        self.assertEqual(self.job().state,State.QUEUED)
        self.assertEqual(self.job().revision,0)
        self.assertIsNone(storage._read_checkpoint(self.db,ID))
        self.assertEqual(self.count(),0)
        self.assertFalse(tuple(self.partial.iterdir()))
        self.assertFalse(tuple(self.objects.iterdir()))

    def test_busy_or_unavailable_destination_refused_before_launch(self):
        self.enqueue()
        with worker_lease(self.fd):
            with self.assertRaises(WorkerBusy):
                self.run_job()
        with worker_lease(self.qfd):
            with self.assertRaises(WorkerBusy):
                self.run_job()
        with patch.object(storage,"inspect_volume",return_value={"status":"blocked"}):
            with self.assertRaises(PermissionError):
                self.run_job()
        self.assertEqual(self.calls,0)
        self.assertEqual(self.job().state,State.QUEUED)

    def test_peer_identity_mismatch(self):
        self.enqueue()
        with self.assertRaises(WireRejected):
            self.run_job(run_worker=lambda r,s,p,c:self.worker(r,s,p,c,peer_id=b"X"*20))
        self.assert_unpublished()

    def test_corrupt_piece_refused(self):
        self.enqueue()
        with self.assertRaises(WireRejected):
            self.run_job(run_worker=lambda r,s,p,c:self.worker(r,s,p,c,corruption=True))
        self.assert_unpublished()

    def test_duplicate_piece_refused(self):
        self.enqueue()
        with self.assertRaises(WireRejected):
            self.run_job(run_worker=lambda r,s,p,c:self.worker(r,s,p,c,duplicate=True))
        self.assert_unpublished()

    def test_full_digest_mismatch_despite_valid_pieces(self):
        self.fixture=replace(FIXTURE,expected_sha256="0"*64)
        self.enqueue()
        with self.assertRaises(WireRejected):
            self.run_job()
        self.assert_unpublished()

    def test_destination_replacement_after_wire_refused(self):
        self.enqueue()
        def worker(r,s,p,c):
            value=self.worker(r,s,p,c)
            self.partial.rename(self.volume/"retained")
            self.partial.mkdir(mode=0o700)
            return value
        with self.assertRaises(PermissionError):
            self.run_job(run_worker=worker)
        self.assert_unpublished()
        self.assertFalse(tuple(self.partial.iterdir()))

    def test_second_relay_attempt_denied_and_closed(self):
        self.enqueue()
        def worker(r,s,p,c):
            result=self.worker(r,s,p,c)
            a,b=socket.socketpair()
            c,d=socket.socketpair()
            try:
                with self.assertRaises(PermissionError):
                    r(b,d)
                self.assertEqual(a.recv(1),b"")
                self.assertEqual(c.recv(1),b"")
            finally:
                for endpoint in (a,b,c,d):
                    endpoint.close()
            return result
        self.assert_staged(self.run_job(run_worker=worker))

    def test_report_without_wire_witness_denied(self):
        self.enqueue()
        with self.assertRaises(PermissionError):
            self.run_job(run_worker=lambda r,s,p,c:DATA)
        self.assert_unpublished()

    def test_worker_output_tampering_refused(self):
        self.enqueue()
        with self.assertRaises(PermissionError):
            self.run_job(run_worker=lambda r,s,p,c:self.worker(r,s,p,c,altered_output=True))
        self.assert_unpublished()

    def test_recover_revocation_and_fresh_authorization(self):
        self.enqueue()
        with self.assertRaises((InterruptedError,PermissionError)):
            self.run_job(run_worker=lambda r,s,p,c:self.worker(r,s,p,c,revoke=True))
        self.assert_unpublished()
        self.assertTrue(self.guardian.status()["stopped"])
        self.guardian.set_stopped(False)
        gates.guarded_recover(self.guardian,self.db,self.fd,ID,1,cancelled=STOP)
        gates.guarded_control(self.guardian,self.db,ID,2,Event.REQUEUE,cancelled=STOP)
        self.assert_staged(self.run_job(3),6)

    def test_stop_resume_after_wire_does_not_refresh_epoch(self):
        self.enqueue()
        def worker(r,s,p,c):
            value=self.worker(r,s,p,c)
            self.guardian.set_stopped(True)
            self.guardian.set_stopped(False)
            return value
        with self.assertRaises(InterruptedError):
            self.run_job(run_worker=worker)
        self.assert_unpublished()

    def test_recovery_blocked_until_worker_and_publication_finish(self):
        self.enqueue()
        def worker(r,s,p,c):
            with self.assertRaises(WorkerBusy):
                gates.guarded_recover(self.guardian,self.db,self.fd,ID,1,cancelled=STOP)
            return self.worker(r,s,p,c)
        self.assert_staged(self.run_job(run_worker=worker))

    def test_requeued_partial_exact_prefix_then_suffix(self):
        self.enqueue()
        self.db.execute("BEGIN IMMEDIATE")
        queue.apply_event(self.db,ID,0,Event.START)
        self.db.commit()
        before=storage.guarded_append(self.guardian,self.db,self.fd,ID,1,
            expected_offset=0,data=PIECES[0],**self.options())
        gates.guarded_recover(self.guardian,self.db,self.fd,ID,1,cancelled=STOP)
        gates.guarded_control(self.guardian,self.db,ID,2,Event.REQUEUE,cancelled=STOP)
        self.assert_staged(self.run_job(3),6)
        self.assertEqual(storage._read_checkpoint(self.db,ID).file_inode,before.file_inode)
        self.assertEqual(self.received_indices,[1,2,3])

    def save_and_requeue(self,data):
        self.enqueue()
        self.db.execute("BEGIN IMMEDIATE")
        queue.apply_event(self.db,ID,0,Event.START)
        self.db.commit()
        saved=storage.guarded_append(self.guardian,self.db,self.fd,ID,1,
            expected_offset=0,data=data,**self.options())
        gates.guarded_recover(self.guardian,self.db,self.fd,ID,1,cancelled=STOP)
        gates.guarded_control(self.guardian,self.db,ID,2,Event.REQUEUE,cancelled=STOP)
        return saved

    def test_native_piece_checkpoint_before_revoke_and_resume_only_suffix(self):
        self.enqueue()
        with self.assertRaises((InterruptedError,PermissionError)):
            self.run_job(run_worker=lambda r,s,p,c:self.worker(r,s,p,c,revoke=True,save_before_revoke=True))
        before=storage._read_checkpoint(self.db,ID)
        self.assertEqual(before.size,len(PIECES[0]))
        self.assertEqual(before.sha256,hashlib.sha256(PIECES[0]).hexdigest())
        self.assertEqual((self.partial/(ID+".partial")).read_bytes(),PIECES[0])
        self.assertEqual(self.count(),0)
        self.guardian.set_stopped(False)
        gates.guarded_recover(self.guardian,self.db,self.fd,ID,1,cancelled=STOP)
        gates.guarded_control(self.guardian,self.db,ID,2,Event.REQUEUE,cancelled=STOP)
        self.assert_staged(self.run_job(3),6)
        self.assertEqual(self.received_indices,[1,2,3])
        self.assertEqual(storage._read_checkpoint(self.db,ID).file_inode,before.file_inode)

    def test_checkpoint_call_after_stop_resume_epoch_refused(self):
        self.enqueue()
        def worker(r,s,p,c):
            value=self.worker(r,s,p,c)
            self.guardian.set_stopped(True)
            self.guardian.set_stopped(False)
            with self.assertRaises(InterruptedError):
                c()
            return value
        with self.assertRaises(InterruptedError):
            self.run_job(run_worker=worker)
        self.assert_unpublished()

    def test_checkpoint_owner_thread_only_and_no_full_before_witness(self):
        self.enqueue()
        def worker(r,s,p,c):
            errors=[]
            def foreign():
                try:
                    c()
                except BaseException as exc:
                    errors.append(exc)
            t=threading.Thread(target=foreign)
            t.start()
            t.join(2)
            self.assertFalse(t.is_alive())
            self.assertEqual(len(errors),1)
            self.assertIsInstance(errors[0],PermissionError)
            value=self.worker(r,s,p,c)
            self.assertEqual(c(),len(DATA)-len(PIECES[-1]))
            self.assertEqual(c(),len(DATA)-len(PIECES[-1]))
            self.assertEqual(self.count(),0)
            return b"X"+value[1:]
        with self.assertRaises(PermissionError):
            self.run_job(run_worker=worker)
        cp=storage._read_checkpoint(self.db,ID)
        self.assertEqual(cp.size,len(DATA)-len(PIECES[-1]))
        self.assertEqual(self.count(),0)

    def test_valid_storage_digest_but_wrong_torrent_piece_refused(self):
        saved=self.save_and_requeue(b"X"*len(PIECES[0]))
        with self.assertRaises(PermissionError):
            self.run_job(3)
        self.assertEqual(self.calls,0)
        self.assertEqual(storage._read_checkpoint(self.db,ID),saved)
        self.assertEqual((self.job().state,self.job().revision),(State.QUEUED,3))

    def test_unaligned_checkpoint_refused_and_preserved(self):
        saved=self.save_and_requeue(PIECES[0][:-1])
        with self.assertRaises(PermissionError):
            self.run_job(3)
        self.assertEqual(self.calls,0)
        self.assertEqual(storage._read_checkpoint(self.db,ID),saved)
        self.assertEqual((self.job().state,self.job().revision),(State.QUEUED,3))

    def test_insufficient_space_keeps_queued_revision(self):
        self.enqueue()
        original=storage._capacity
        def capacity(fd,required,reserve):
            if os.fstat(fd).st_ino==self.partial.stat().st_ino:
                raise OSError("fixture capacity exhausted")
            return original(fd,required,reserve)
        with patch.object(storage,"_capacity",capacity):
            with self.assertRaises(OSError):
                self.run_job()
        self.assertEqual((self.job().state,self.job().revision),(State.QUEUED,0))
        self.assertEqual(self.calls,0)

    def test_preflight_revocation_leaves_job_queued(self):
        self.save_and_requeue(PIECES[0])
        original=native.verified_prefix
        def verify(*args):
            value=original(*args)
            self.guardian.set_stopped(True)
            self.guardian.set_stopped(False)
            return value
        with patch.object(native,"verified_prefix",verify):
            with self.assertRaises(InterruptedError):
                self.run_job(3)
        self.assertEqual((self.job().state,self.job().revision),(State.QUEUED,3))
        self.assertEqual(self.calls,0)

    def test_preflight_concurrent_pause_is_not_overwritten(self):
        self.save_and_requeue(PIECES[0])
        original=native.verified_prefix
        def verify(*args):
            value=original(*args)
            gates.guarded_control(self.guardian,self.db,ID,3,Event.PAUSE,cancelled=STOP)
            return value
        with patch.object(native,"verified_prefix",verify):
            with self.assertRaises(PermissionError):
                self.run_job(3)
        self.assertEqual((self.job().state,self.job().revision),(State.PAUSED,4))
        self.assertEqual(self.calls,0)

    def kill_fixture_controller(self, operation):
        """Kill only our own forked synthetic controller at an exact barrier.

        No inherited live SQLite connections and no external network or child
        native process: the peer/engine in these tests are socketpair threads.
        A timeout is a failure, never an accepted simulated crash.
        """
        self.db.close()
        self.qdb.close()
        pid=os.fork()
        if pid==0:
            try:
                self.db=sqlite3.connect(self.jobs/"jobs.sqlite",timeout=.15)
                self.qdb=sqlite3.connect(self.qroot/"objects.sqlite",timeout=.15)
                self.guardian=self.guard({gates.ENQUEUE,gates.RECOVER,gates.CONTROL,*native.ACTIONS,
                                           "guardian.stop","guardian.resume"})
                operation()
            except BaseException:
                import traceback
                traceback.print_exc()
                os._exit(78)
            os._exit(79)
        try:
            deadline=monotonic()+15
            while True:
                finished,status=os.waitpid(pid,os.WNOHANG)
                if finished==pid:
                    pid=None
                    break
                if monotonic()>=deadline:
                    self.fail("Fixture controller did not reach crash barrier")
                sleep(.02)
            self.assertTrue(os.WIFSIGNALED(status),os.waitstatus_to_exitcode(status))
            self.assertEqual(os.WTERMSIG(status),signal.SIGKILL)
        finally:
            if pid is not None:
                try:
                    os.kill(pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid,0)
            self.db=sqlite3.connect(self.jobs/"jobs.sqlite",timeout=.15)
            self.qdb=sqlite3.connect(self.qroot/"objects.sqlite",timeout=.15)
            self.addCleanup(self.db.close)
            self.addCleanup(self.qdb.close)
        with worker_lease(self.fd),worker_lease(self.qfd):
            pass
        self.assertEqual(self.db.execute("PRAGMA quick_check").fetchone(),("ok",))
        self.assertEqual(self.qdb.execute("PRAGMA quick_check").fetchone(),("ok",))

    @staticmethod
    def hard_exit():
        os.kill(os.getpid(),signal.SIGKILL)
        raise AssertionError("Expected process death")

    def recover_and_requeue(self,revision):
        gates.guarded_recover(self.guardian,self.db,self.fd,ID,revision,cancelled=STOP)
        gates.guarded_control(self.guardian,self.db,ID,revision+1,Event.REQUEUE,cancelled=STOP)
        return revision+2

    @unittest.skipUnless(hasattr(os,"fork"),"Linux process-crash fixture")
    def test_sigkill_after_committed_prefix_restores_only_missing_pieces(self):
        self.enqueue()
        def kill_after_piece(index,checkpoint):
            if index==0:
                self.assertEqual(checkpoint(),len(PIECES[0]))
                self.hard_exit()
        self.kill_fixture_controller(lambda:self.run_job(run_worker=lambda r,s,p,c:
            self.worker(r,s,p,c,after_piece=kill_after_piece)))
        cp=storage._read_checkpoint(self.db,ID)
        self.assertEqual(cp.size,len(PIECES[0]))
        self.assertEqual(cp.sha256,hashlib.sha256(PIECES[0]).hexdigest())
        self.assertEqual(self.count(),0)
        self.assertEqual(self.job().state,State.TRANSFERRING)
        revision=self.recover_and_requeue(1)
        self.assert_staged(self.run_job(revision),revision+3)
        self.assertEqual(self.received_indices,[1,2,3])

    def crash_before_partial_commit(self, prior):
        self.enqueue()
        original=storage._transaction
        publications=0
        def kill_before_commit(guardian,db,actions,operation,**kwargs):
            nonlocal publications
            if operation.__name__=="publish":
                publications+=1
                if publications==prior+1:
                    def pending():
                        operation() # metadata written but NOT committed
                        self.hard_exit()
                    return original(guardian,db,actions,pending,**kwargs)
            return original(guardian,db,actions,operation,**kwargs)
        def controller():
            with patch.object(storage,"_transaction",kill_before_commit):
                self.run_job(run_worker=lambda r,s,p,c:self.worker(r,s,p,c,
                    after_piece=lambda i,checkpoint:checkpoint()))
        self.kill_fixture_controller(controller)
        cp=storage._read_checkpoint(self.db,ID)
        if prior:
            self.assertEqual(cp.size,len(PIECES[0]))
            self.assertEqual(cp.sha256,hashlib.sha256(PIECES[0]).hexdigest())
        else:
            self.assertIsNone(cp)
        path=self.partial/(ID+".partial")
        retained=b"".join(PIECES[:prior+1])
        self.assertEqual(path.read_bytes(),retained)
        stamp=storage._stamp(path.stat())
        self.assertEqual(self.count(),0)
        revision=self.recover_and_requeue(1)
        with self.assertRaises(PermissionError):
            self.run_job(revision)
        self.assertEqual((self.job().state,self.job().revision),(State.QUEUED,revision))
        self.assertEqual(self.calls,0)
        self.assertEqual(storage._read_checkpoint(self.db,ID),cp)
        self.assertEqual(path.read_bytes(),retained)
        self.assertEqual(storage._stamp(path.stat()),stamp)
        self.assertEqual(self.count(),0)

    @unittest.skipUnless(hasattr(os,"fork"),"Linux process-crash fixture")
    def test_sigkill_before_first_checkpoint_retains_unmatched_file(self):
        self.crash_before_partial_commit(0)

    @unittest.skipUnless(hasattr(os,"fork"),"Linux process-crash fixture")
    def test_sigkill_before_next_checkpoint_retains_unmatched_tail(self):
        self.crash_before_partial_commit(1)

    @unittest.skipUnless(hasattr(os,"fork"),"Linux process-crash fixture")
    def test_sigkill_after_complete_checkpoint_needs_no_retransmission(self):
        self.enqueue()
        def controller():
            with patch.object(handoff,"_handoff_owned",side_effect=lambda *a,**k:self.hard_exit()):
                self.run_job()
        self.kill_fixture_controller(controller)
        self.assertEqual(storage._read_checkpoint(self.db,ID).sha256,DIGEST)
        self.assertEqual(self.count(),0)
        revision=self.recover_and_requeue(1)
        self.assert_staged(self.run_job(revision,run_worker=lambda *a:self.fail("Unexpected relaunch")),revision+3)

    @unittest.skipUnless(hasattr(os,"fork"),"Linux process-crash fixture")
    def test_sigkill_after_quarantine_commit_reuses_exact_receipt(self):
        self.enqueue()
        original=handoff._stage_owned
        def stage(*args,**kwargs):
            original(*args,**kwargs)
            self.hard_exit()
        def controller():
            with patch.object(handoff,"_stage_owned",stage):
                self.run_job()
        self.kill_fixture_controller(controller)
        self.assertEqual(self.job().state,State.VERIFYING)
        self.assertEqual(self.count(),1)
        item=self.qdb.execute("SELECT id FROM quarantine_items").fetchone()[0]
        revision=self.recover_and_requeue(2)
        result=self.run_job(revision,run_worker=lambda *a:self.fail("Unexpected relaunch"))
        self.assert_staged(result,revision+3)
        self.assertEqual(result.item_id,item)

    def test_full_exact_checkpoint_needs_no_native_worker(self):
        self.save_and_requeue(DATA)
        self.assert_staged(self.run_job(3,run_worker=lambda *args:self.fail("Unneeded download")),6)
        self.assertEqual(self.calls,0)

    def test_outbound_request_for_retained_piece_rejected(self):
        saved=self.save_and_requeue(PIECES[0])
        with self.assertRaises(WireRejected):
            self.run_job(3,run_worker=lambda r,s,p,c:self.worker(r,s,p,c,request_retained=True))
        self.assertEqual(storage._read_checkpoint(self.db,ID),saved)
        self.assertEqual(self.count(),0)

    def test_unsolicited_retained_piece_rejected(self):
        saved=self.save_and_requeue(PIECES[0])
        with self.assertRaises(WireRejected):
            self.run_job(3,run_worker=lambda r,s,p,c:self.worker(r,s,p,c,send_retained=True))
        self.assertEqual(storage._read_checkpoint(self.db,ID),saved)
        self.assertEqual(self.count(),0)

    def test_reserved_handoff_retry_no_native_relaunch(self):
        self.enqueue()
        original=handoff._stage_owned
        def stage(*args,**kwargs):
            value=original(*args,**kwargs)
            self.guardian.set_stopped(True)
            return value
        with patch.object(handoff,"_stage_owned",stage):
            with self.assertRaises(InterruptedError):
                self.run_job()
        self.assertEqual(self.job().state,State.VERIFYING)
        self.assertEqual(self.count(),1)
        self.guardian.set_stopped(False)
        gates.guarded_recover(self.guardian,self.db,self.fd,ID,2,cancelled=STOP)
        gates.guarded_control(self.guardian,self.db,ID,3,Event.REQUEUE,cancelled=STOP)
        self.assert_staged(self.run_job(4,run_worker=lambda r,s,p,c:self.fail("Unexpected relaunch")),7)
        self.assertEqual(self.calls,1)

    def test_reserved_handoff_corrupt_checkpoint_fails_before_start(self):
        self.enqueue()
        with patch.object(handoff,"_stage_owned",side_effect=RuntimeError("fixture stop at intent")):
            with self.assertRaises(RuntimeError):
                self.run_job()
        self.assertEqual(self.job().state,State.VERIFYING)
        rev=self.recover_and_requeue(2)
        path=self.partial/(ID+".partial")
        path.write_bytes(b"X"+DATA[1:])
        with self.assertRaises(PermissionError):
            self.run_job(rev)
        self.assertEqual((self.job().state,self.job().revision),(State.QUEUED,rev))
        self.assertEqual(self.calls,1)
        self.assertEqual(self.count(),0)
        self.assertEqual(path.read_bytes(),b"X"+DATA[1:])


class NativeControllerHarnessTests(unittest.TestCase):
    def test_real_child_fixture_coordinator_revocation_and_retry(self):
        # Real child process and socketpair, but fake native protocol client and
        # fake decoys because network namespace sandbox is unavailable here.
        # Launcher runs the same controller with actual libtorrent/bwrap.
        from test_library_torrent_isolation_fixture import spec,report
        class FakeDecoys:
            def __init__(self,root):
                pass
            def __enter__(self):
                return self
            def __exit__(self,*args):
                pass
            def spec(self):
                return spec()
            def assert_quiet(self):
                pass

        def command(destination,s):
            code = r"""
import socket,struct,sys
from pathlib import Path
h=bytes.fromhex(sys.argv[1])
s=socket.socket(fileno=0)
s.settimeout(5)
def exact(n):
    b=bytearray()
    while len(b)<n:
        p=s.recv(n-len(b))
        if not p: raise EOFError()
        b.extend(p)
    return bytes(b)
s.sendall(b'\x13BitTorrent protocol'+bytes(8)+h+bytes(20))
exact(68)
exact(6)
s.sendall(struct.pack('>IB',1,2))
assert exact(5)==struct.pack('>IB',1,1)
first=int(sys.argv[4])
path=Path(sys.argv[2],'fixture.bin')
data=bytearray(path.read_bytes()[:first*16384] if first else b"")
for i in range(first,4):
    s.sendall(struct.pack('>IBIII',13,6,i,0,16384))
    assert exact(13)==struct.pack('>IBII',16393,7,i,0)
    data.extend(exact(16384))
Path(sys.argv[2],'fixture.bin').write_bytes(data)
s.shutdown(socket.SHUT_WR)
assert not s.recv(1)
s.close()
print(sys.argv[3])
"""
            result=report(s)
            first=s.get("resume_size",0)//16384
            if "resume_size" in s:
                result["rechecked_pieces"]=first
            return [sys.executable,"-c",code,MANIFEST.info_hash.hex(),str(destination),json.dumps(result),str(first)]
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            with job_harness.fixture_volume(root) as (uuid,mountpoint), \
                 patch.object(job_harness,"Decoys",FakeDecoys), \
                 patch.object(isolation,"build_command",side_effect=command), \
                 redirect_stdout(io.StringIO()) as log:
                job_harness.qualify(root,uuid,mountpoint)
            self.assertIn("leases released",log.getvalue())



if __name__=="__main__":
    unittest.main()
