# V1.2.6 R6b — Cooperative single-batch translation worker

## Launcher evidence
Owner reported 854 passed, 912 subtests, 30.83s, at
6e49c136f28854bacfc634cbecf2ae892e5ec22d (R6a). No failure.
Previous R5c1 exact model native evidence and R4 Portuguese ASR
failures remain unchanged.

## Scoped implementation
Internal fixture controller admits exactly one unfinished batch by
its current durable revision. Requires independent execute-fixture,
inspect and checkpoint permissions, exact R5c1 V2 model digest and
existing deterministic wire request. No arbitrary command or model
name is introduced. Reuse private directory flock, persistent DB
directory/inode checks, single-link private regular file, synchronous
FULL (or stronger), durable journal modes and max 250ms SQLite busy
timeout. The cooperating lease spans preflight, trusted runner
lifetime including teardown, and atomic checkpoint. Explicit retry
starts from the last verified revision; no automatic retry. No
inference for stale, complete, busy, denied or invalid jobs.

Capture original Guardian epoch and cooperative deadline (maximum
180 seconds per batch). Propagate stop predicate and deadline to
the trusted fixture callback. Check again after callback and bind
the checkpoint to the original epoch and all three permissions.
STOP followed by RESUME cannot authorize an old result. Keep the
Guardian publication lock out of inference. The runner must poll
the predicate before launch and during work, own teardown and
return only after cleanup. R6b is NOT a native supervisor: cannot
force an uncooperative callback to terminate, prove teardown or
enforce wall/CPU/memory caps itself. No change to existing R5c1
resource or artifact gates. Native integration/qualification remains
next; no server, path supplied by model, default grant, route,
private user media, publication, download or production activation.
The cooperative DB lease assumes all future workers use the same
trusted private directory; not defense against same-UID bypass.
The lower-level R6a ledger remains independently guarded and
dormant. No master integration; PR #150 draft.

## Verification
29 focused translation unittest methods on Python 3.12.16 and
3.13.5, including six new worker methods: ordered resume and no
replay after reopen, independent permissions and wrong/stale request
denied before callback, actual competing process denied by flock,
STOP+RESUME invalidation, cooperative deadline and malformed
response/failure, private-file and busy timeout checks. Fixture
callbacks only; no native translation executed in development.
Partial library regression: 41 modules, 415 collected, 414 passed,
one skipped (full app absent), 20.042s. Excludes the same three
pytest-only scanner modules as R6a; expected R7e negative-path
diagnostic is not a failure. Launcher full library regression pending.
Rollback by reverting the worker, internal epoch plumbing, new
tests and this checkpoint; no production database migration.
