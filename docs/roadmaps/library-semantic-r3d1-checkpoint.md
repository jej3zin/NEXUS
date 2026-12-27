# NEXUS V1.2.8 R3d1 — Correct Guardian epoch property integration

2026-12-26. PR #152, draft, branch `feature/v1.2.8-library-semantic`.
Base `2268e8b91a0df29f9a06680280243dcbc246fdf1`, parent
`8285d7c68e6a075937eae44191b9c5f6a0505570`.

## Launcher failure and fix

R3d user transcript: exact manager/kernel caps PASS (2 GiB, 100% CPU,
zero swap, 64 tasks); service failed at `epoch=guardian.epoch()` with
TypeError before any sandbox probe. Service runtime 1.578s, CPU 1.437s,
memory peak 305.7M, swap 0B. Unit and cgroup collected PASS. R3d overall
FAILED; native isolation and STOP must not be marked qualified.

Root cause: RuntimeGuardian.epoch is a property, not a method. Previous
tests verified the readiness and guard contract but did not drive the
actual Guardian orchestration. Extract the existing probe sequence into
one callable used by the real supervisor and tests, read the property
directly, and require both STOP and resume audit records. Reject a fresh
attempt while stopped and again with the old epoch after resume. No
change to Guardian, sandbox policy, resource limits, artifact pins, or
production authority.

## Evidence

Exact parent Git blobs for supervisor, tests, Guardian and R3d checkpoint
matched. Three new tests exercise the production probe-sequence function
with a real private SQLite Guardian, failure if a held probe is not
interrupted, and two actual local subprocesses (normal exit; killed on
STOP and reaped, pipe closed). The subprocess test substitutes sandbox
and cgroup sampling/cleanup checks; it does not assert native isolation.
All eight focused cases passed. Python 3.12.16 partial workspace: 55 modules,
528 cases, 527 passed, one skipped (full app checkout unavailable), zero
errors or failures, 23.533s. Three pytest-only scanner modules omitted
because pytest unavailable; no dependencies installed. Real systemd/bwrap
qualification remains pending on Launcher.

Next: repeat exact Launcher R3d1 full library pytest and native preflight.
No R4 activation, real inference, master merge, or changes to active
services. Rollback: discard the draft correction. Prior R3c artifact
qualification remains valid evidence for its exact SHA, not new runtime
qualification.
