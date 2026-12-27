# NEXUS V1.2.8 R5c — Abrupt semantic controller crash and restart

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
parent `82f943f0107c5d7a9ab90bb769a032e7b9dc43dc`.

## Launcher R5b acceptance (owner-supplied)

994 tests and 1215 subtests passed in 34.16s. Live exact source send STOP,
directory lease contention denial, no revoked result, stale approval
replay denied, fresh attempt after reopen and correct fact-claim/fiction
rankings. Native complete responses rejected after intentional fixture
ctime drift; original bytes, inode, size, mtime and source checkpoints
preserved. Group peak 672997376 bytes (641.8 MiB), tasks 31, swap zero,
CPU 18797242 usec, wall 20.968s; service 21.330s, collected, no
OOM/ceiling events or live descendants. Not physical ext4 or production.

## R5c scope

- Opt-in `--source-crash` only in existing exact capped qualification unit.
  Preserve previous R4/R5 modes. Fork owned dedicated controller after
  creating and closing the source ledger. New child Guardian opens its
  private SQLite audit and issues its own independent fixture approvals.
  Use the existing guarded semantic coordinator and selected fixed source
  request; no query or source vector accepted before crash.
- Hold the actual transmitted source request before response read. Trusted
  marker binds attempt digest, expected exact source request digest and
  native direct child PID. Validate controller/native parentage, cgroup
  membership and live pidfds. Reuse previously qualified dedicated
  subreaper lifecycle helpers; kill only the exact controller via pidfd.
  Existing bwrap die-with-parent must terminate the native subprocess;
  require its pidfd readable, all descendants reaped, and singleton capped
  cgroup. Any failed death/cleanup gate remains failure; no successful
  claim based on emergency cleanup. This does not prove inference was
  actively computing at the instant of kill.
- Reopen unchanged metadata ledger and Guardian audit; confirm child's
  independent approval allow events and released queue lease. Approvals
  are process-local, not persisted. A separate prior-instance grant set
  must fail before admission after restart; do not transfer child tokens
  or claim replay of its actual consumed tokens. Issue fresh grants,
  require distinct attempt identity, complete native fact/fiction rankings,
  exact original bytes/inodes/timestamps and identical checkpoint DB.
  No partial vector checkpoint or published result exists to resume.
- Same isolated fixed inputs, pinned model/engine, 2 GiB/100% CPU/64 tasks,
  zero swap, 120s service limit; no real source access, canonical memory,
  persistent vector index, route, production or master change. Physical
  ext4 and full backend/CI remain separate next gates.

## Development evidence

Partial Python 3.12.16 workspace. Prior branch and changed-file blob
identities verified; four inspected unchanged dependency blobs matched.
Initial local crash test failed because a newly opened Guardian could
not consume another instance's approvals; fixed by issuing child-local
grants and testing prior-instance rejection explicitly. Final semantic
suite: 63 tests passed, 0.981s. New tests exercise actual fork/SIGKILL,
pidfd and descendant reaping using a synthetic Python child with parent
death signal, local SQLite recovery, independent grant audit, retry and
invalid/truncated marker rejection. Native Ollama/bwrap and cgroup
checks mocked in development. Broad regression: 57 modules, 551 tests,
550 passed, one full-checkout skip, zero failures/errors, 24.529s.
Three pytest-only scanner modules excluded (pytest unavailable).
No dependency installation. Launcher native execution and full library
pytest remain required.

`/usr/bin/python scripts/qualify_library_semantic_native.py --models-dir /var/lib/ollama --source-crash`

Rollback: discard draft changes; no active-state changes.
