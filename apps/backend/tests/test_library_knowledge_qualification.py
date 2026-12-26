"""Qualification fixture guards and evidence, never physical qualification."""
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import qualify_library_knowledge as q
sys.path.remove(str(SCRIPTS))

UUID="808244f3-573c-4993-8c38-910e7080de2f"


class QualificationTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        (self.root/"Library").mkdir(mode=0o700)

    def test_reject_root_mismatch_readonly_and_wrong_fs(self):
        with patch.object(q.subprocess,"check_output",side_effect=AssertionError("unexpected findmnt")):
            with self.assertRaises(RuntimeError):
                q.physical_target("/",UUID)
            with self.assertRaises(RuntimeError):
                q.physical_target(str(self.root),"bad-uuid")
        base={"target":str(self.root),"uuid":UUID,"fstype":"ext4","options":"rw,relatime"}
        for changes in ({"uuid":"bad"},{"fstype":"exfat"},{"options":"ro,relatime"},
                        {"target":str(self.root/"Library")}):
            with self.subTest(changes=changes),patch.object(q.subprocess,"check_output",
                return_value=json.dumps({"filesystems":[dict(base,**changes)]})), \
                patch.object(q,"inspect_volume",side_effect=AssertionError("invalid mount accepted")):
                with self.assertRaises(RuntimeError):
                    q.physical_target(str(self.root),UUID)
        with patch.object(q.subprocess,"check_output",return_value=json.dumps({"filesystems":[base]})), \
                patch.object(q,"inspect_volume",return_value={"status":"blocked"}):
            with self.assertRaises(RuntimeError):
                q.physical_target(str(self.root),UUID)
        with patch.object(q.subprocess,"check_output",return_value=json.dumps({"filesystems":[base]})), \
                patch.object(q,"inspect_volume",return_value={"status":"available"}), \
                patch.object(q,"inspect_capacity",return_value={"status":"blocked"}):
            with self.assertRaises(RuntimeError):
                q.physical_target(str(self.root),UUID)

    def test_exclusive_fixture_leaf_and_file_never_overwritten(self):
        with q.fixture_volume(self.root) as (_,_,volume):
            with ExitStack() as stack:
                library=q.open_dir(stack,volume,"Library",volume,fresh=False)
                fixture=q.open_dir(stack,library,"fixture",volume,fresh=True)
                with self.assertRaises(FileExistsError):
                    q.open_dir(stack,library,"fixture",volume,fresh=True)
                q.write_new(fixture,"source",b"original")
                with self.assertRaises(FileExistsError):
                    q.write_new(fixture,"source",b"replacement")
                os.symlink("fixture","alias",dir_fd=library)
                with self.assertRaises(OSError):
                    q.open_dir(stack,library,"alias",volume,fresh=False)
                self.assertEqual((self.root/"Library/fixture/source").read_bytes(),b"original")

    @unittest.skipUnless(hasattr(os,"fork"),"Linux crash fixture")
    def test_complete_fixture_and_evidence_hashes(self):
        previous=os.umask(0o077)
        try:
            with q.fixture_volume(self.root) as (uuid,mountpoint,volume):
                result=q.qualifies(volume,uuid,mountpoint)
        finally:
            os.umask(previous)
        evidence=json.loads((result/"evidence.json").read_bytes())
        self.assertTrue(evidence["synthetic"])
        self.assertFalse(evidence["physical_ext4"])
        self.assertFalse(evidence["production_qualified"])
        self.assertEqual(len(evidence["jobs"]),2)
        self.assertEqual(len(evidence["hits"]),4)
        self.assertTrue(all(len(job["checkpoint_sha256"])==10 for job in evidence["jobs"]))
        self.assertEqual(evidence["ledger_sha256"],sha256((result/"queue/progress.sqlite").read_bytes()).hexdigest())
        self.assertEqual(evidence["guardian_sha256"],sha256((result/"security/guardian.sqlite").read_bytes()).hexdigest())
        for source in evidence["sources"]:
            path=result/"Originals"/source["filename"]
            self.assertEqual(source["source_sha256"],sha256(path.read_bytes()).hexdigest())
            self.assertEqual(source["stamp"],list(q.stamp(path.stat())))


if __name__=="__main__":
    unittest.main()
