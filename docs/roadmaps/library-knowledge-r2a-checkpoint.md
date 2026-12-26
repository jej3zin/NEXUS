# V1.2.7 R2a — Exact source claim and bounded knowledge preview
Parent R1 903e471773e78df7d4ff11b08c8a06b53e67c368; PR #151 remains draft.
R1 reconciled canonical ingestion, learning and search; both V1.2.6 post-merge
checks passed. R2a is a pure byte preview contract, not guarded file access.
SourceClaim binds volume UUID, explicit Library root and exact inventoried
relative UTF-8 path, inode, size, mtime, ctime, kind, SHA-256 and eligibility
evidence digest claim. The existing knowledge_stage.manifest is reused for
TXT and JSONL only, max 1 MiB and existing 100-record stage ceiling.
Ordered record hashes retain duplicate occurrences in the preview even where
canonical staging deduplicates. Identity binds all metadata and batch hash.
Source paths and record text are not returned in Preview or its repr.
Cancel before/after bounded parser; not an interruptible parser.
No file I/O, DB writes, Guardian approval, classification, automatic
publication, new production routes or new dependencies. Claimed eligibility
digest alone is never proof of authority, provenance authenticity or safety.
New dormant prefix library_knowledge_ and route aliases tested in previous
boundary suite. Existing canonical ingestion endpoints are unchanged.
Guarded FD reads, actual approval and eligibility, bounded snapshot,
source drift and durable checkpoint are R2b/later. No physical/native test
or real content in R2a.

## Verification
Python 3.12.16 partial workspace: exact base copies of existing parser,
format, SQLite and staging modules fetched for tests (not changed in PR).
7 focused unittest methods PASS; boundary 8 methods, 1 skipped because
full application unavailable. Syntax compiled. Broader unittest run:
45 modules, 437 collected, 436 passed, 1 skipped, 20.041 s; three pytest-only
modules (scanner input, snapshot, workflow) excluded because pytest absent.
A deliberate negative fixture printed R7e FAILED but suite passed.
Full Launcher pytest for all library tests and exact candidate CI pending.
No new physical read or model inference; no production authority claimed.
