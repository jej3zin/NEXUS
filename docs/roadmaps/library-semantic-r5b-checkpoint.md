# NEXUS V1.2.8 R5b — Source observation recheck and native STOP challenge

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
parent `adf2a9ae405c5d94653548fe9b9b5ac32d00bd18`.

## Launcher R5a acceptance (owner-supplied)

989 tests and 1215 subtests passed in 34.18s. Seven native Nomic embeddings
(768 dimensions, pinned engine and manifest). Three exact fact-claim hits
and two separate fiction hits; repeated record bytes linked to distinct
source jobs, ordinals and checkpoints. Relevant fact-claim cosine scores
0.6964164580252524 and 0.6859310329026753 above negative
0.5944453197948907. Original bytes/inodes/timestamps and durable checkpoints
unchanged, audit and cleanup passed. Group peak 473083904 bytes (451.1 MiB),
30 tasks, zero swap, CPU 13750901 usec, wall 14.972s. Service 15.389s,
collected with no OOM/ceiling or live descendants.
Fact claims are not verified facts. No physical ext4 or production claim.

## R5b scope

- Close the source-observation gap in the existing semantic coordinator:
  capture volume and ancestor identities at the authorized read, rewalk
  the pinned scope before inference and again after resource cleanup in the
  final Guardian publication section. Check exact file type, inode, size,
  mtime, ctime, link count, mount and ancestor identity, plus unchanged
  ledger checkpoints. No extra payload read or eligibility token replay.
  This is a metadata/path check, not a filesystem transaction, snapshot,
  or guarantee against privileged writers or modification after that check.
- Opt-in `--source-challenge` maintains previous fixture modes. During the
  first classified attempt, accept one real query response then hold the
  first actual source request after send, before reading its response.
  Challenge the live directory lease (separate open description must fail
  with WorkerBusy), STOP the private Guardian, confirm no result and
  cleanup, reopen unchanged ledger. Resume with fresh exact approvals and
  a different attempt; replay of consumed grants must fail before admission.
  Held request proof does not establish that the engine was still computing
  at the exact instant of STOP.
- After both positive rankings, run one more fiction attempt and deliberately
  change then restore mode on a generated file after the last native response.
  Require ctime drift, unchanged bytes, inode, size and mtime, and rejection
  by the final coordinator recheck. Confirm no ranking result for that
  attempt; the prior positive rankings remain historical fixture evidence.
  Only intentional synthetic ctime changes; no actual library accessed.
- Same isolated CPU native profile, pinned engine/manifest, fixed inputs and
  caps (2 GiB/100% CPU/64 tasks/zero swap), no production grants or memory.
  No persisted vectors/results; digest-only evidence. Abrupt controller kill
  and physical ext4 remain separate gates. Contention claim limited to the
  live directory lease, not full production scheduling.
  
## Development evidence

Partial Python 3.12.16 workspace. 61 semantic tests passed (0.985s); five
new cases include source modification during inference, exact-byte file
replacement during cleanup, no extra payload read, STOP/replay/retry/drift
sequence and rejection if STOP never occurs. Broad regression: 57 modules,
549 tests, 548 passed, one full-checkout skip, zero errors/failures, 22.365s.
Three pytest-only scanner modules excluded (pytest unavailable); no package
installation. Native transport and cgroup mocked for development; temporary
source files, SQLite, actual Guardian and lease/metadata checks exercised.
Launcher native execution and full pytest required.

`/usr/bin/python scripts/qualify_library_semantic_native.py --models-dir /var/lib/ollama --source-challenge`

Rollback: discard draft changes; no changes to production or master.
