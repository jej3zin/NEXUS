# R6d — Fail-closed admission and process-crash recovery qualification

NEXUS v1.2.4, draft PR #148, feature/v1.2.4-content-acquisition.
Parent bf2671e2c13b218d260d3817d33f8e9412999a3b;
master base 331347293c9147066108b70838e019173376b2c3.
25 Dec 2026, America/Sao_Paulo. R6c Launcher receipt recorded separately.

## Changes

- Native fixture admission now takes an exact queued plan (job, checkpoint,
  reserved handoff intent and other storage budgets), without consuming START.
  Under cooperative DB and both destination directory leases, preflight the
  available pinned volume, free capacity and exact regular partial identity;
  hash all retained complete pieces before START, including reserved handoff
  retries. For a handoff intent compare the full source/checkpoint binding and
  destination identity. Refuse unmatched files/tails, changed checkpoints,
  incorrect metainfo, unavailable capacity and revocation without consuming
  the queued revision or launching a worker. Recheck the plan under the same
  Guardian epoch and transaction immediately before START; a concurrent
  metadata change or pause is not overwritten.
- Storage metadata inspection optionally accepts the exact queued state for
  this preflight. Actual append retains its active-state requirement and all
  previous integrity, capacity, lease and durability checks.
- No grant, migration, API, automatic restart, external network, automatic
  truncation, deletion, or release. An uncommitted file or tail intentionally
  stays blocked; no claim of crash-atomic file/SQLite updates. A committed
  verified partial resumes via the existing explicit recover/requeue sequence.
  A fully committed checkpoint or linked quarantine object can be retried
  without repeating transfer or creating another quarantine item.

## Development evidence

Five Linux SIGKILL barriers, each in an actual separate forked synthetic
controller with independent SQLite connections. Parent closes the DBs before
forking, verifies that its exact child really died from SIGKILL within 15s,
reopens both databases, checks quick_check and cooperative leases, retries
only via the authorized metadata transitions. Socketpair wire peers and
engine are synthetic threads, real filesystem/SQLite/Guardian/lease
operations. Physical volume discovery is substituted.

1. After verified prefix commit while transfer is incomplete: same prefix
   survives, revision requeued, only missing piece indices requested.
2. After first file fsync and pending metadata INSERT, before DB commit:
   no row, orphan file preserved, retry blocked before START or new sockets.
3. After next file fsync and pending metadata UPDATE, before DB commit:
   prior row unchanged while unmatched tail retained byte-for-byte, retry
   blocked before START or new sockets.
4. After a complete verified checkpoint, before handoff: no new transfer,
   exact single pending quarantine object.
5. After quarantine metadata/link commit, before confirmation: exact same
   item reverified and confirmed, no duplicate and no new transfer.

Four further cases: insufficient capacity, concurrent pause, stop/resume
epoch during preflight, corrupt reserved handoff partial. Existing wrong
or unaligned-prefix tests also require unchanged queued revision.

Python 3.12.16 and 3.13.5: 235 targeted library unittest cases passed each
(22 modules, nine new tests); eight repeat runs of the 34-case native
job suite passed, changed modules compiled. Command: from apps/backend
load test_library_* modules with unittest, excluding the three pytest-only
modules test_library_scanner_input, test_library_scanner_snapshot and
test_library_scanner_workflow. Run targeted repeat with
python -m unittest discover -s tests -p 'test_library_acquisition_native_job.py' -q.
Cloud has no pytest or qualified libtorrent/bwrap environment; full Launcher
pytest and actual native regression pending. SIGKILL of an actual native
sandbox controller with native child cleanup, power-loss durability, and
noncooperating writer or hardware guarantees are NOT established by this
test. No conversion of unmatched bytes to a verified checkpoint.

## Launcher acceptance

Fetch exact candidate, run all test_library_*.py via existing Python 3.12
pytest environment. Optional direct crash evidence:
python -m unittest discover -s tests -p 'test_library_acquisition_native_job.py' -v
from apps/backend (the tests kill only their own synthetic child).
Run the unchanged R6c isolated native acceptance script against R6d; explicit
--fixture-filesystem substitutes discovery, or --data-dir on a separately
approved writable ext4 mount. No sudo, no real downloads, no production data.

Remaining: actual non-root ext4 qualification, native-child abrupt-death
cleanup qualification, production broker/policy/resource qualification and
R7 adversarial regression/independent acceptance. R6d is a candidate, not
production or certification. CI and merge remain pending; no merge/deploy.

## Operator receipt

Launcher at exact 1969205bfb8a3bc1265dc349f69a045cdedc8647:
680 passed, 345 subtests passed, no failures or warnings, 13.37 seconds,
R6d REGRESSION PASS. Actual native controller SIGKILL and physical ext4 were
not included in this receipt. The R6c CI runs both later completed successfully
(51884459090 validation and 51884459095 Foundation). R6d validation
51885053126 completed successfully; Foundation 51885053131 was still in
progress when preparing R7a.
