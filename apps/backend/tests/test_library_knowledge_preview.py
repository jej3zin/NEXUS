from dataclasses import replace
from hashlib import sha256
import unittest

from nexus import knowledge_stage
from nexus.library_inventory import InventoryEntry
from nexus.library_knowledge_preview import MAX_BYTES, SourceClaim, preview


DATA = b'{"text":"fixture"}\n{"text":"fixture"}\n'
ROOT = b"Library/Documents"
NO = lambda: False


def claim(data=DATA, kind="jsonl", path=ROOT+b"/fixture.jsonl", **kwargs):
    entry = InventoryEntry(path, len(data), 11, 12, 13)
    return SourceClaim("fixture-volume", ROOT, entry, kind,
                       sha256(data).hexdigest(), "a"*64, **kwargs)


class PreviewTests(unittest.TestCase):
    def test_reuses_canonical_manifest_and_preserves_ordered_occurrences(self):
        c = claim()
        p = preview(c, DATA, cancelled=NO)
        meta, records = knowledge_stage.manifest("jsonl", DATA)
        self.assertEqual(p.batch_sha256, meta["digest"])
        self.assertEqual(p.source_sha256, meta["file_digest"])
        self.assertEqual(p.record_sha256, tuple(r.digest for r in records))
        self.assertEqual(len(p.record_sha256), 2)
        self.assertEqual(p.record_sha256[0], p.record_sha256[1])
        self.assertEqual(p, preview(c, DATA, cancelled=NO))
        self.assertTrue(p.review_required)
        self.assertFalse(p.production_qualified)
        self.assertNotIn("fixture.jsonl", repr(c))
        self.assertNotIn('{"text"', repr(p))

    def test_each_source_binding_changes_identity(self):
        c = claim()
        baseline = preview(c, DATA, cancelled=NO)
        for other in (
            replace(c, volume_uuid="other"),
            replace(c, root=b"Library/Documents/Sub", entry=replace(c.entry, path=ROOT+b"/Sub/fixture.jsonl")),
            replace(c, entry=replace(c.entry, path=ROOT+b"/other.jsonl")),
            replace(c, entry=replace(c.entry, inode=99)),
            replace(c, entry=replace(c.entry, mtime_ns=99)),
            replace(c, entry=replace(c.entry, ctime_ns=99)),
            replace(c, eligibility_evidence_sha256="b"*64),
        ):
            with self.subTest(other=other):
                result = preview(other, DATA, cancelled=NO)
                self.assertNotEqual(result.identity, baseline.identity)
                self.assertEqual(result.batch_sha256, baseline.batch_sha256)

    def test_exact_bytes_and_type_required(self):
        c = claim()
        for data in (DATA[:-1], DATA+b" ", b"x"*len(DATA), bytearray(DATA)):
            with self.subTest(data=type(data)), self.assertRaises(ValueError):
                preview(c, data, cancelled=NO)
        with self.assertRaises(ValueError):
            preview(object(), DATA, cancelled=NO)

    def test_path_and_root_fail_closed(self):
        for path in (b"/Library/Documents/a.jsonl", b"Library/Other/a.jsonl",
                     ROOT+b"/../a.jsonl", ROOT+b"//a.jsonl",
                     ROOT+b"/QuArAnTiNe/a.jsonl", ROOT+b"/Derivatives/a.jsonl",
                     ROOT+b"/Security/a.jsonl", ROOT+b"/Incomplete/a.jsonl",
                     ROOT+b"/\x00a.jsonl", ROOT+b"/\xff.jsonl",
                     ROOT+b"/a.exe", ROOT+b"/a.txt"):
            with self.subTest(path=path), self.assertRaises((PermissionError, ValueError)):
                claim(path=path)
        with self.assertRaises(PermissionError):
            replace(claim(), root=b"Library")

    def test_caps_invalid_claims_and_parser_errors(self):
        c = claim()
        for changes in ({"volume_uuid": "../escape"}, {"sha256": "unknown"},
                        {"eligibility_evidence_sha256": ""},
                        {"kind": "sqlite"},
                        {"entry": replace(c.entry, size=MAX_BYTES+1)},
                        {"entry": replace(c.entry, inode=True)},
                        {"entry": replace(c.entry, ctime_ns=-1)}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(c, **changes)
        for data in (b'{"a":1,"a":2}\n', b'{"a":NaN}\n', b'{"a":1}\n'*101):
            with self.subTest(data=data[:30]), self.assertRaises(ValueError):
                preview(claim(data), data, cancelled=NO)

    def test_txt_preserves_canonical_blocks(self):
        data = "Texto sintético com acentuação.\n".encode()
        c = claim(data, "txt", ROOT+b"/fixture.txt")
        p = preview(c, data, cancelled=NO)
        meta, records = knowledge_stage.manifest("txt", data)
        self.assertEqual(p.batch_sha256, meta["digest"])
        self.assertEqual(p.record_sha256, tuple(r.digest for r in records))

    def test_cancel_before_and_after_parser(self):
        c = claim()
        for flags in ((True,), (False, True)):
            seq = iter(flags)
            with self.subTest(flags=flags), self.assertRaises(InterruptedError):
                preview(c, DATA, cancelled=lambda: next(seq))


if __name__ == "__main__":
    unittest.main()
