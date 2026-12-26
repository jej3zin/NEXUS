import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_media_subtitles as s
from nexus import library_media_translation as t
from nexus import library_media_translation_ollama as o
from nexus import library_media_translation_progress as p

SOURCE = s.render_srt(tuple(s.Cue(i, i*2000, i*2000+1800, f"Read book {i}.")
                            for i in range(1, 10)))
INPUTS = dict(expected_source_sha256=t._digest(SOURCE), source_language_claim="en",
              glossary=(t.GlossaryTerm("book", "livro"),),
              profile=t.TranslationProfile("a"*64, o.MODEL_ID_PREFIX+"b"*52))
NO = lambda: False
ACTIONS = {p.CREATE, p.CHECKPOINT, p.INSPECT, "guardian.stop", "guardian.resume"}


def response(batch, text="Leia o livro."):
    return json.dumps(dict(model=o.MODEL, response=json.dumps({"translations":
        [{"index": i, "text": text} for i in range(1,batch.count+1)]}),
        done=True, done_reason="stop", prompt_eval_count=300, eval_count=40)).encode()


class ProgressTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/"progress.sqlite"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(lambda: self.db.close())
        p.initialize(self.db)
        self.guardian = RuntimeGuardian(self.root/"guardian.sqlite", Policy(frozenset(ACTIONS)))
        self.plan = p.plan(SOURCE, **INPUTS)

    def create(self, **kw):
        return p.guarded_create(self.guardian, self.db, SOURCE, cancelled=NO, **dict(INPUTS, **kw))

    def inspect(self, **kw):
        return p.guarded_inspect(self.guardian, self.db, SOURCE, cancelled=NO, **dict(INPUTS, **kw))

    def checkpoint(self, i, raw=None, **kw):
        args = dict(INPUTS, expected_revision=i, expected_wire_sha256=self.plan.batches[i].wire_sha256,
                    status=200,cancelled=NO)
        args.update(kw)
        return p.guarded_checkpoint(self.guardian, self.db, SOURCE,
            response(self.plan.batches[i]) if raw is None else raw, **args)

    def test_deterministic_batches_and_budget(self):
        self.assertEqual(self.plan, p.plan(SOURCE, **INPUTS))
        self.assertEqual([(b.first,b.count) for b in self.plan.batches], [(1,4),(5,4),(9,1)])
        for b in self.plan.batches:
            self.assertEqual(s.parse_srt(b.source)[0].start_ms, b.first*2000)
        self.assertNotEqual(self.plan.identity, p.plan(SOURCE, **dict(INPUTS, glossary=())).identity)
        long_source = s.render_srt(tuple(s.Cue(i,i*2000,i*2000+1500,"a"*500)
                                       for i in range(1,8)))
        plan = p.plan(long_source, **dict(INPUTS, expected_source_sha256=t._digest(long_source)))
        self.assertEqual(sum(b.count for b in plan.batches),7)
        self.assertTrue(all(b.count <= 4 for b in plan.batches))
        self.assertNotIn("Read book",repr(self.plan))

    def test_resume_and_complete_exact_timing(self):
        self.create()
        self.assertEqual(self.checkpoint(0).completed,1)
        self.db.close()
        self.db = sqlite3.connect(self.path)
        p.initialize(self.db)
        progress, review = self.inspect()
        self.assertEqual(progress.completed,1)
        self.assertIsNone(review)
        self.checkpoint(1)
        self.checkpoint(2)
        progress, review = self.inspect()
        self.assertTrue(progress.review_required)
        self.assertFalse(progress.production_qualified)
        self.assertEqual((progress.completed,progress.total),(3,3))
        self.assertEqual(review.derivative.source_sha256,t._digest(SOURCE))
        self.assertEqual([(c.index,c.start_ms,c.end_ms) for c in s.parse_srt(SOURCE)],
                         [(c.index,c.start_ms,c.end_ms) for c in s.parse_srt(review.derivative.output)])
        self.assertEqual([c.index for c in review.cues],list(range(1,10)))
        self.assertNotIn("Leia o livro",repr(review))

    def test_stale_wrong_order_and_invalid_response(self):
        self.create()
        for i, raw, opts in [(1,None,{}),(0,b"{}",{}),(0,None,{"status":302}),
                             (0,None,{"expected_wire_sha256":"f"*64}),
                             (0,None,{"expected_revision":True})]:
            with self.subTest(i=i,opts=opts), self.assertRaises(ValueError):
                self.checkpoint(i,raw,**opts)
        self.assertEqual(self.inspect()[0].completed,0)
        self.checkpoint(0)
        with self.assertRaises(ValueError):
            self.checkpoint(0)
        with self.assertRaises(sqlite3.IntegrityError):
            self.create()
        self.assertEqual(self.inspect()[0].completed,1)

    def test_exact_input_and_tampering(self):
        self.create()
        self.checkpoint(0)
        with self.assertRaises(ValueError):
            self.inspect(glossary=())
        self.db.execute("UPDATE media_translation_checkpoints SET envelope_sha256=?",("f"*64,))
        self.db.commit()
        with self.assertRaises(ValueError):
            self.inspect()
        with self.assertRaises(ValueError):
            self.checkpoint(1)

    def test_cancel_rolls_back_and_revocation(self):
        self.create()
        def cancelled():
            return self.db.execute("SELECT count(*) FROM media_translation_checkpoints").fetchone()[0] > 0
        with self.assertRaises(InterruptedError):
            self.checkpoint(0,cancelled=cancelled)
        self.assertEqual(self.inspect()[0].completed,0)
        original = p._accepted
        def revoke(*args):
            result = original(*args)
            self.guardian.set_stopped(True)
            return result
        with patch.object(p,"_accepted",side_effect=revoke), self.assertRaises(PermissionError):
            self.checkpoint(0)
        self.guardian.set_stopped(False)
        self.assertEqual(self.inspect()[0].completed,0)

    def test_abrupt_exit_before_commit(self):
        self.create()
        self.checkpoint(0)
        self.db.close()
        code = """
import os, sys, sqlite3
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from test_library_media_translation_progress import *
root = Path(sys.argv[2])
db = sqlite3.connect(root/"progress.sqlite")
g = RuntimeGuardian(root/"guardian.sqlite", Policy(frozenset(ACTIONS)))
batch = p.plan(SOURCE, **INPUTS).batches[1]
def crash():
    if db.execute("SELECT count(*) FROM media_translation_checkpoints").fetchone()[0] == 2:
        os._exit(77)
    return False
p.guarded_checkpoint(g, db, SOURCE, response(batch), expected_revision=1,
    expected_wire_sha256=batch.wire_sha256, status=200, cancelled=crash, **INPUTS)
"""
        result = subprocess.run([sys.executable, "-c", code,
            str(Path(__file__).resolve().parent), str(self.root)], timeout=15)
        self.db = sqlite3.connect(self.path)
        self.assertEqual(result.returncode,77)
        self.assertEqual(self.inspect()[0].completed,1)
        self.assertEqual(self.checkpoint(1).completed,2)

    def test_permissions_independent_and_db_capacity(self):
        self.create()
        self.guardian = RuntimeGuardian(self.root/"restricted.sqlite",Policy(frozenset({p.INSPECT})))
        self.assertEqual(self.inspect()[0].completed,0)
        with self.assertRaises(PermissionError):
            self.checkpoint(0)
        with self.assertRaises(PermissionError):
            self.create()
        self.guardian = RuntimeGuardian(self.root/"create.sqlite",Policy(frozenset({p.CREATE})))
        with self.assertRaises(PermissionError):
            self.inspect()
        with patch.object(p,"MAX_JOBS",1), self.assertRaises(ValueError):
            self.create(glossary=())

    def test_competing_connections_and_corrupt_sequence(self):
        self.create()
        other = sqlite3.connect(self.path)
        self.addCleanup(other.close)
        self.checkpoint(0)
        with self.assertRaises(ValueError):
            p.guarded_checkpoint(self.guardian, other, SOURCE,response(self.plan.batches[0]),
                expected_revision=0,expected_wire_sha256=self.plan.batches[0].wire_sha256,
                status=200,cancelled=NO,**INPUTS)
        self.db.execute("DELETE FROM media_translation_checkpoints")
        self.db.commit()
        with self.assertRaises(ValueError):
            self.inspect()

if __name__ == "__main__":
    unittest.main()
