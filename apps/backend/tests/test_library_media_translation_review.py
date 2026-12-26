from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_storage as storage
from nexus import library_media_store as m
from nexus import library_media_subtitles as s
from nexus import library_media_translation as t
from nexus import library_media_translation_ollama as o
from nexus import library_media_translation_progress as p
from nexus import library_media_translation_review as r
from nexus.library_inventory import InventoryEntry
from nexus.library_media_translation_artifacts import DIGEST

SOURCE = b"1\n00:00:01,000 --> 00:00:05,000\nAlice reads the book.\n"
INPUTS = dict(expected_source_sha256=sha256(SOURCE).hexdigest(),
              source_language_claim="en", glossary=(t.GlossaryTerm("book","livro"),),
              profile=t.TranslationProfile("a"*64,DIGEST))
DECISIONS = (s.Translation(1,"Alice lê o livro."),)
EVIDENCE = sha256(b"synthetic eligibility").hexdigest()
NO = lambda: False


class TranslationReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        volume = self.root/"volume"
        self.src = volume/"Library/Movies/fixture.srt"
        self.src.parent.mkdir(parents=True)
        self.src.write_bytes(SOURCE)
        self.store = volume/"Library/Derivatives/Media"
        self.store.mkdir(parents=True,mode=0o700)
        self.scope=m.Scope("test-volume",str(volume),"Library/Movies","Library/Derivatives/Media",0)
        info=self.src.stat()
        self.entry=InventoryEntry(b"Library/Movies/fixture.srt",info.st_size,
                                 info.st_mtime_ns,info.st_ino,info.st_ctime_ns)
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        p.initialize(self.db)
        self.allowed=frozenset({p.CREATE,p.CHECKPOINT,p.INSPECT,m.READ,m.PUBLISH,m.INSPECT,
                                "guardian.stop","guardian.resume"})
        self.guardian=RuntimeGuardian(self.root/"guardian.sqlite",
                    Policy(self.allowed,frozenset({m.ELIGIBILITY,m.REVIEW_APPROVAL})))
        p.guarded_create(self.guardian,self.db,SOURCE,cancelled=NO,**INPUTS)
        self.plan=p.plan(SOURCE,**INPUTS)
        self.raw=json.dumps(dict(model=o.MODEL,done=True,done_reason="stop",
            prompt_eval_count=100,eval_count=30,response=json.dumps(
                {"translations":[{"index":1,"text":"Alice leu o livro."}]}))).encode()
        @contextmanager
        def pin(uuid,mountpoint):
            self.assertEqual((uuid,mountpoint),("test-volume",str(volume)))
            fd=os.open(volume,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                yield fd
            finally:
                os.close(fd)
        for module,name,value in ((m,"pin_volume",pin),
            (storage,"mount_id_matches",lambda fd,path:path==volume),
            (storage,"inspect_volume",lambda uuid,mount:{"status":"available"})):
            patched=patch.object(module,name,value)
            patched.start()
            self.addCleanup(patched.stop)

    def checkpoint(self):
        p.guarded_checkpoint(self.guardian,self.db,SOURCE,self.raw,
            expected_revision=0,expected_wire_sha256=self.plan.batches[0].wire_sha256,
            status=200,cancelled=NO,**INPUTS)
        return p.guarded_inspect(self.guardian,self.db,SOURCE,cancelled=NO,**INPUTS)[1]

    def prepare(self,candidate,decisions=DECISIONS):
        return r.guarded_prepare_review(self.guardian,self.db,SOURCE,self.scope,self.entry,decisions,
            expected_candidate_sha256=candidate,eligibility_evidence_sha256=EVIDENCE,
            cancelled=NO,**INPUTS)

    def approvals(self,plan):
        scope=plan.intent.approval_scope(self.scope)
        return dict(eligibility_approval=self.guardian.approve(m.ELIGIBILITY,scope),
                    review_approval=self.guardian.approve(m.REVIEW_APPROVAL,scope))

    def publish(self,plan,decisions=DECISIONS,**kwargs):
        return r.guarded_publish_reviewed(self.guardian,self.db,SOURCE,self.scope,self.entry,decisions,
            expected_candidate_sha256=plan.candidate_sha256,expected_review_sha256=plan.review_sha256,
            eligibility_evidence_sha256=EVIDENCE,cancelled=NO,**INPUTS,**kwargs)

    def test_explicit_correction_and_provenance(self):
        candidate=self.checkpoint()
        self.assertEqual(candidate.cues[0].translated_text,"Alice leu o livro.")
        self.assertEqual(candidate.cues[0].flags,())
        plan=self.prepare(candidate.identity)
        self.assertEqual(plan.changed_indices,(1,))
        self.assertNotEqual(plan.intent.output_sha256,candidate.derivative.output_sha256)
        tokens=self.approvals(plan)
        result=self.publish(plan,**tokens)
        path=self.store/result.version_id
        self.assertEqual(s.parse_srt((path/"subtitle.srt").read_bytes())[0].text,"Alice lê o livro.")
        data=json.loads((path/"manifest.json").read_bytes())
        self.assertEqual(data["schema"],2)
        self.assertEqual(data["review_evidence_sha256"],plan.review_sha256)
        self.assertEqual(data["eligibility_evidence_sha256"],EVIDENCE)
        self.assertEqual(self.src.read_bytes(),SOURCE)
        self.assertTrue(result.review_required)
        self.assertFalse(result.production_qualified)
        self.assertEqual(result,m.guarded_inspect(self.guardian,self.scope,plan.intent,
                                                   result.version_id,cancelled=NO))
        with self.assertRaises(PermissionError):
            self.publish(plan,**tokens)

    def test_incomplete_or_changed_review_rejected(self):
        with self.assertRaises(ValueError):
            self.prepare("a"*64)
        candidate=self.checkpoint()
        with self.assertRaises(ValueError):
            self.prepare(candidate.identity,())
        with self.assertRaises(ValueError):
            self.prepare("f"*64)
        plan=self.prepare(candidate.identity)
        tokens=self.approvals(plan)
        with self.assertRaises(PermissionError):
            self.publish(plan,(s.Translation(1,"Alice leu o livro."),),**tokens)
        self.assertEqual(list(self.store.iterdir()),[])

    def test_envelope_change_same_candidate_text_invalidates_review(self):
        candidate=self.checkpoint()
        plan=self.prepare(candidate.identity)
        tokens=self.approvals(plan)
        data=json.loads(self.raw)
        data["eval_count"]=31
        raw=json.dumps(data).encode()
        self.db.execute("UPDATE media_translation_checkpoints SET envelope=?,envelope_sha256=?",
                        (raw,sha256(raw).hexdigest()))
        self.db.commit()
        with self.assertRaises(ValueError):
            self.publish(plan,**tokens)
        self.assertEqual(list(self.store.iterdir()),[])

    def test_independent_tokens_and_revocation(self):
        plan=self.prepare(self.checkpoint().identity)
        for key in ("eligibility_approval","review_approval"):
            tokens=self.approvals(plan)
            tokens[key]="invalid"
            with self.assertRaises(PermissionError):
                self.publish(plan,**tokens)
        tokens=self.approvals(plan)
        self.guardian.set_stopped(True)
        self.guardian.set_stopped(False)
        with self.assertRaises(PermissionError):
            self.publish(plan,**tokens)
        self.assertEqual(list(self.store.iterdir()),[])

    def test_raw_store_cannot_skip_review_for_reviewed_intent(self):
        plan=self.prepare(self.checkpoint().identity)
        tokens=self.approvals(plan)
        with self.assertRaises(PermissionError):
            m.guarded_publish(self.guardian,self.scope,plan.intent,plan.proposals,
                              approval=tokens["eligibility_approval"],cancelled=NO)
        # An ALLOW policy is not an independent human approval.
        self.guardian=RuntimeGuardian(self.root/"allow.sqlite",Policy(
            self.allowed|{m.REVIEW_APPROVAL},frozenset({m.ELIGIBILITY})))
        token=self.guardian.approve(m.ELIGIBILITY,plan.intent.approval_scope(self.scope))
        with self.assertRaises(PermissionError):
            self.publish(plan,eligibility_approval=token,review_approval="invalid")
        self.assertEqual(list(self.store.iterdir()),[])

    def test_source_change_rejected_after_exact_review(self):
        plan=self.prepare(self.checkpoint().identity)
        tokens=self.approvals(plan)
        self.src.write_bytes(SOURCE.replace(b"reads",b"wrote"))
        with self.assertRaises((PermissionError,ValueError)):
            self.publish(plan,**tokens)
        self.assertEqual(list(self.store.iterdir()),[])


if __name__ == "__main__":
    unittest.main()
