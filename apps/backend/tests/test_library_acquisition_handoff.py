"""Real local SQLite, Guardian, descriptor and copy operations; mock volume discovery only."""
from contextlib import contextmanager
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_storage as storage
from nexus import library_acquisition_handoff as handoff
from nexus import library_acquisition_http as http
from nexus import library_acquisition_torrent as bt
from nexus.library_acquisition_state import Event, State
from nexus.library_quarantine_guardian import STAGE
from nexus.library_quarantine_store import initialize
from nexus.library_quarantine_stage import initialize_objects
from nexus.library_quarantine_worker import WorkerBusy, worker_lease
from test_library_acquisition_http import fixture_server, response, BODY as HTTP_BODY, ETAG
from test_library_acquisition_torrent import torrent, BODY as BT_BODY, PEER

ID = "a"*32
UUID = "test-volume"
STOP = lambda: False


class HandoffTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db_dir = self.root/"queue"
        self.volume = self.root/"volume"
        self.partial = self.volume/"partial"
        self.q_dir = self.root/"objects"
        self.q_db_dir = self.root/"qdb"
        for folder in (self.db_dir,self.volume,self.partial,self.q_dir,self.q_db_dir):
            folder.mkdir(mode=0o700)
        self.path = self.db_dir/"queue.sqlite"
        self.q_path = self.q_db_dir/"quarantine.sqlite"
        self.db = sqlite3.connect(self.path,timeout=.15)
        self.qdb = sqlite3.connect(self.q_path,timeout=.15)
        self.addCleanup(lambda: self.db.close())
        self.addCleanup(lambda: self.qdb.close())
        queue.initialize(self.db)
        initialize(self.qdb)
        initialize_objects(self.qdb)
        handoff.initialize_links(self.qdb)
        self.db_fd = os.open(self.db_dir,os.O_RDONLY|os.O_DIRECTORY)
        self.q_fd = os.open(self.q_dir,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.db_fd)
        self.addCleanup(os.close,self.q_fd)
        self.guardian = self.make_guardian({gates.ENQUEUE,gates.CONTROL,gates.RECOVER,
            storage.STORAGE,handoff.HANDOFF,STAGE,http.QUALIFY,
            "guardian.stop","guardian.resume"})

        @contextmanager
        def pin(uuid,mountpoint):
            if (uuid,mountpoint) != (UUID,str(self.volume)):
                raise RuntimeError("Wrong volume")
            fd = os.open(self.volume,os.O_RDONLY|os.O_DIRECTORY)
            try:
                yield fd
            finally:
                os.close(fd)
        for name, replacement in (("pin_volume",pin),
                ("mount_id_matches",lambda fd,path: path==self.volume),
                ("inspect_volume",lambda uuid,mp: {"status":"available"})):
            mock = patch.object(storage,name,replacement)
            mock.start()
            self.addCleanup(mock.stop)
        self.source = http.Source(queue.Protocol.HTTP,8080,"/fixture",len(HTTP_BODY),
            hashlib.sha256(HTTP_BODY).hexdigest(),ETAG)
        self.policy = http.Policy(self.source.digest,4096,5)

    def make_guardian(self, actions):
        return RuntimeGuardian(self.root/"guardian.sqlite",Policy(allowed=frozenset(actions)))

    def start(self, request_id=ID):
        if isinstance(self.source, bt.Fixture):
            protocol,src,policy,budget = (queue.Protocol.BITTORRENT,self.source.source_digest,
                self.source.policy_digest,self.source.max_bytes)
        else:
            protocol,src,policy,budget = (self.source.protocol,self.source.digest,
                self.policy.digest,self.policy.max_bytes)
        gates.guarded_enqueue(self.guardian,self.db,request_id,protocol,src,policy,budget,cancelled=STOP)
        self.db.execute("BEGIN IMMEDIATE")
        queue.apply_event(self.db,request_id,0,Event.START)
        self.db.commit()

    def append(self, data=HTTP_BODY, request_id=ID):
        return storage.guarded_append(self.guardian,self.db,self.db_fd,request_id,1,
            uuid=UUID,mountpoint=str(self.volume),relative_dir="partial",
            expected_offset=0,data=data,reserve_bytes=0,cancelled=STOP)

    def run_handoff(self, revision=1, request_id=ID, **kwargs):
        opts = dict(source=self.source,policy=self.policy,uuid=UUID,
                    mountpoint=str(self.volume),relative_dir="partial",reserve_bytes=0,cancelled=STOP)
        opts.update(kwargs)
        return handoff.guarded_handoff(self.guardian,self.db,self.db_fd,self.qdb,self.q_fd,
                                       request_id,revision,**opts)

    def count(self):
        return self.qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()[0]

    def assert_receipt(self, result, body=HTTP_BODY, request_id=ID):
        self.assertEqual(queue._get(self.db,request_id).state,State.QUARANTINED)
        self.assertEqual(result.sha256,hashlib.sha256(body).hexdigest())
        self.assertEqual(result.size,len(body))
        row = self.qdb.execute("""SELECT i.state,o.object_name FROM quarantine_items i
            JOIN quarantine_objects o ON o.item_id=i.id WHERE i.id=?""",(result.item_id,)).fetchone()
        self.assertEqual(row[0],"pending")
        self.assertEqual((self.q_dir/row[1]).read_bytes(),body)
        self.assertEqual((self.partial/(request_id+".partial")).read_bytes(),body)

    def test_real_http_fetch_then_receipt_and_idempotency(self):
        with fixture_server(response()) as (port,_,requests):
            self.source=replace(self.source,port=port)
            self.policy=replace(self.policy,source_digest=self.source.digest)
            self.start()
            result=http.guarded_fetch_fixture(self.guardian,self.db,self.db_fd,ID,1,
                source=self.source,policy=self.policy,cancelled=STOP)
            self.assertTrue(requests)
        self.append(result.data)
        receipt=self.run_handoff()
        self.assert_receipt(receipt)
        self.assertEqual(receipt.revision,3)
        self.assertEqual(self.run_handoff(3),receipt)
        self.assertEqual(self.count(),1)
        self.assertTrue(self.guardian.audit(action=handoff.HANDOFF))
        self.assertTrue(self.guardian.audit(action=STAGE))

    def test_native_compatible_single_file_torrent_exact_piece_hashes(self):
        self.source=bt.Fixture(torrent(),hashlib.sha256(BT_BODY).hexdigest(),PEER,len(BT_BODY))
        self.policy=None
        self.start()
        self.append(BT_BODY)
        self.assert_receipt(self.run_handoff(),BT_BODY)

    def test_multifile_refused_without_state_change(self):
        self.source=bt.Fixture(torrent([((b"a",),1),((b"b",),len(BT_BODY)-1)]),
            hashlib.sha256(BT_BODY).hexdigest(),PEER,len(BT_BODY))
        self.policy=None
        self.start()
        self.append(BT_BODY)
        with self.assertRaises(PermissionError):
            self.run_handoff()
        self.assertEqual(queue._get(self.db,ID).state,State.TRANSFERRING)
        self.assertEqual(self.count(),0)

    def test_wrong_source_incomplete_wrong_bytes_no_staging(self):
        self.start()
        with self.assertRaises(PermissionError):
            self.run_handoff()
        self.append(b"X"*len(HTTP_BODY))
        with self.assertRaises(PermissionError):
            self.run_handoff()
        with self.assertRaises(PermissionError):
            self.run_handoff(source=replace(self.source,path="/other"))
        self.assertEqual(queue._get(self.db,ID).state,State.TRANSFERRING)
        self.assertEqual(self.count(),0)

    def test_tampered_partial_and_checkpoint_refused(self):
        self.start()
        self.append()
        path=self.partial/(ID+".partial")
        path.write_bytes(b"X"*len(HTTP_BODY))
        with self.assertRaises(PermissionError):
            self.run_handoff()
        self.assertEqual(self.count(),0)

    def test_distinct_jobs_same_hash_remain_independently_quarantined(self):
        self.start()
        self.append()
        first=self.run_handoff()
        other="b"*32
        self.start(other)
        self.append(request_id=other)
        second=self.run_handoff(request_id=other)
        self.assert_receipt(second,request_id=other)
        self.assertNotEqual(first.item_id,second.item_id)
        self.assertEqual(self.count(),2)

    def test_cancel_after_stage_commit_and_retry_after_reopen(self):
        self.start()
        self.append()
        original=handoff._stage_owned
        stopped=False
        def stage(*args,**kwargs):
            nonlocal stopped
            result=original(*args,**kwargs)
            stopped=True
            return result
        with patch.object(handoff,"_stage_owned",stage):
            with self.assertRaises(InterruptedError):
                self.run_handoff(cancelled=lambda: stopped)
        self.assertEqual(queue._get(self.db,ID).state,State.VERIFYING)
        self.assertEqual(self.count(),1)
        self.assertIsNone(self.db.execute("SELECT item_id FROM acquisition_handoffs").fetchone()[0])
        self.db.close()
        self.qdb.close()
        self.db=sqlite3.connect(self.path,timeout=.15)
        self.qdb=sqlite3.connect(self.q_path,timeout=.15)
        self.assert_receipt(self.run_handoff(2))
        self.assertEqual(self.count(),1)

    @unittest.skipUnless(hasattr(os,"fork"),"Linux process-crash fixture")
    def test_process_exit_after_quarantine_commit(self):
        self.start()
        self.append()
        self.db.close()
        self.qdb.close()
        pid=os.fork()
        if pid==0:
            try:
                self.db=sqlite3.connect(self.path,timeout=.15)
                self.qdb=sqlite3.connect(self.q_path,timeout=.15)
                original=handoff._stage_owned
                def stage(*args,**kwargs):
                    original(*args,**kwargs)
                    os._exit(77)
                with patch.object(handoff,"_stage_owned",stage):
                    self.run_handoff()
            except BaseException:
                os._exit(78)
            os._exit(79)
        _,status=os.waitpid(pid,0)
        self.db=sqlite3.connect(self.path,timeout=.15)
        self.qdb=sqlite3.connect(self.q_path,timeout=.15)
        self.assertEqual(os.waitstatus_to_exitcode(status),77)
        self.assertEqual(queue._get(self.db,ID).state,State.VERIFYING)
        self.assertEqual(self.count(),1)
        self.assert_receipt(self.run_handoff(2))
        self.assertEqual(self.count(),1)

    def test_revocation_after_stage_recover_requeue_and_retry(self):
        self.start()
        self.append()
        original=handoff._stage_owned
        def stage(*args,**kwargs):
            result=original(*args,**kwargs)
            self.guardian.set_stopped(True)
            return result
        with patch.object(handoff,"_stage_owned",stage):
            with self.assertRaises(InterruptedError):
                self.run_handoff()
        with self.assertRaises(PermissionError):
            self.run_handoff(2)
        self.guardian.set_stopped(False)
        gates.guarded_recover(self.guardian,self.db,self.db_fd,ID,2,cancelled=STOP)
        gates.guarded_control(self.guardian,self.db,ID,3,Event.REQUEUE,cancelled=STOP)
        self.db.execute("BEGIN IMMEDIATE")
        queue.apply_event(self.db,ID,4,Event.START)
        self.db.commit()
        with self.assertRaises(PermissionError):
            storage.guarded_append(self.guardian,self.db,self.db_fd,ID,5,
                uuid=UUID,mountpoint=str(self.volume),relative_dir="partial",
                expected_offset=len(HTTP_BODY),data=b"x",reserve_bytes=0,cancelled=STOP)
        self.assert_receipt(self.run_handoff(5))
        self.assertEqual(self.count(),1)

    def test_corrupt_staged_object_never_confirms(self):
        self.start()
        self.append()
        original=handoff._stage_owned
        def stage(*args,**kwargs):
            result=original(*args,**kwargs)
            next(self.q_dir.iterdir()).write_bytes(b"X"*len(HTTP_BODY))
            return result
        with patch.object(handoff,"_stage_owned",stage):
            with self.assertRaises(RuntimeError):
                self.run_handoff()
        with self.assertRaises(RuntimeError):
            self.run_handoff(2)
        self.assertEqual(queue._get(self.db,ID).state,State.VERIFYING)
        self.assertEqual(self.count(),1)

    def test_distinct_permissions_busy_and_generic_confirmation_denied(self):
        self.start()
        self.append()
        with worker_lease(self.q_fd):
            with self.assertRaises(WorkerBusy):
                self.run_handoff()
        for allowed in ({STAGE},{handoff.HANDOFF}):
            with patch.object(self,"guardian",self.make_guardian(allowed)):
                with self.assertRaises(PermissionError):
                    self.run_handoff()
        self.db.execute("BEGIN IMMEDIATE")
        queue.apply_event(self.db,ID,1,Event.TRANSFER_FINISHED)
        with self.assertRaises(PermissionError):
            queue.apply_event(self.db,ID,2,Event.QUARANTINE_CONFIRMED)
        self.db.rollback()
        self.assertEqual(self.count(),0)

    def test_reserved_destination_cannot_change_after_failure(self):
        self.start()
        self.append()
        with patch.object(handoff,"_stage_owned",side_effect=OSError("fixture failure")):
            with self.assertRaises(OSError):
                self.run_handoff()
        other=self.root/"other"
        other.mkdir(mode=0o700)
        fd=os.open(other,os.O_RDONLY|os.O_DIRECTORY)
        try:
            with patch.object(self,"q_fd",fd):
                with self.assertRaises(PermissionError):
                    self.run_handoff(2)
        finally:
            os.close(fd)
        self.assert_receipt(self.run_handoff(2))

    def test_v2_migration_preserves_checkpoint(self):
        self.start()
        cp=self.append()
        self.db.execute("DROP TABLE acquisition_handoffs")
        self.db.execute("PRAGMA user_version=2")
        self.db.commit()
        queue.initialize(self.db)
        self.assertEqual(storage._read_checkpoint(self.db,ID),cp)
        self.assert_receipt(self.run_handoff())


if __name__=="__main__":
    unittest.main()
