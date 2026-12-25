# R4.42 — Supervised scanner admission recovery (25/12/2026)

PR #147; parent 45a6cea39257b58fda4d8d1ca1e30b6828d395ea.

## Physical evidence from previous gate
R4.41a: 7 unit tests passed; real encrypted ZIP returned Heuristics.Encrypted.Zip FOUND, encrypted_content / suspicious. Reduced-limit compressed fixture returned OK, no_detection_coverage_unproven / suspicious (not an explicit limit alert). Both scanner units ended and admission became available. No proof of exhaustive coverage; CLEAN remains disabled.

## Implementation
- Dedicated internal permission library.quarantine.scanner.recover, no default grant, no public endpoint, no automatic invocation. Guardian authorization and final publication lease check the same epoch, stop latch and cancellation; real Guardian authorization/audit and revocation exercised in test.
- Caller must be a trusted operator that has confirmed previous controller/worker is finished and cannot submit a late launch. Exact expected generated unit is mandatory. Recovery does not attempt to stop a unit or any process, does not release quarantined bytes and does not modify items/evidence.
- Same stable private lock inode, exclusive nonblocking flock. Recovery requires an existing marker, exact matching bytes and validated ownership/mode/type/link count. Refuses malformed/mismatched/empty markers, ongoing admitted workers and replaced markers. Rechecks identity and bytes immediately before truncation, never unlinks the lock. Best-effort restoration if truncation succeeds but fsync fails; persistent storage failure is surfaced and requires operator intervention.
- Passive systemd show checks load/active state, MainPID, ControlPID and cgroup; list-jobs rejects pending exact scanner jobs; two consistent manager observations around local checks. Conservative visible same-UID systemd-run launcher absence check reads process names only, never argv/environment. Confirms expected cgroup population in the ordinary cgroup-v2 user service tree; populated=0 includes descendants (https://docs.kernel.org/admin-guide/cgroup-v2.html). Missing/unreadable/nonstandard manager/cgroup evidence fails closed. No sudo, signals, policy changes, or install changes.
- This is a cooperative recovery gate for the current user, not protection against hostile same-UID processes or arbitrary launcher races. Operator prerequisite remains mandatory; a passive probe cannot prove an arbitrary future launch will not occur. Recovery does not atomically reconcile interrupted DB rows; existing item recovery still requires exclusive worker ownership. No change to scanner command, coverage or production activation.

## Development evidence
10 recovery tests (real Guardian allow/deny/revoke/audit plus simulated manager, actual flock/marker, synthetic cgroup tree), 7 admission, 7 coverage, 14 executor, 8 signatures = 46 PASS. Compileall PASS. Full pytest and physical systemd/cgroup recovery not run in development environment. Operator validation uses a temporary private marker and benign generated service, never the active production lock.

## Next gate
Test denied recovery while benign fixture unit is active, successful supervised recovery after its exit, unchanged lock inode and released admission in temporary runtime, Guardian audit. Failure must retain marker. Then review R5 authorization and coverage/release limitations; no automatic CLEAN or release.
