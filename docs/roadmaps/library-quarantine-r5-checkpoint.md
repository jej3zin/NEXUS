# R5 — Authorized review and release evaluation (25/12/2026)

PR #147; parent d3eca7d0b32b384df95e8ddf6e90c2bf6235aa5f; internal isolated development only.

## Previous physical acceptance
R4.42a: 10 recovery tests passed; benign active systemd service blocked recovery, after stop the same marker inode was cleared, admission restored, Guardian audit present. R4.41a detected encrypted ZIP; reduced-limit compressed file returned OK without explicit alert and remained suspicious. Complete analysis coverage remains unqualified.

## R5 policy and implementation
- The canonical v1.2.3 specification calls for authorized review and release policy, no execution, no automatic deletion, no default grants. This revision implements review and an evaluation gate, not a byte-release operation.
- Explicit review intent KEEP_QUARANTINED or REQUEST_RELEASE; separate existing Guardian permissions library.quarantine.review and library.quarantine.release are required for review and release evaluation respectively. No default grants, no model/HTTP/UI entry points, no automatic action. A request and Guardian authorization to evaluate are not human approval to export; no actual export authorization or token is implemented.
- Reverify SHA-256, size, ownership/access constraints and identity of the isolated object; cap review at 64 MiB; check current revision, history, matching evidence and current policy. Compare immutable snapshot fingerprint again in final transaction; detect replacement/modification via pinned descriptor/path metadata before commit. Cooperating private-storage model only, not protection against hostile same-UID DB/file writers.
- Additive explicit initialization of quarantine_reviews and quarantine_release_evaluations in private schema v1. Append receipts with item, revision, state, SHA-256, evidence digest, policy, intent, blocker and UTC time. Release evaluation requires the exact current review receipt and a separate authorization; persists only outcome blocked. Guardian audit also records permission checks; neither is a signed/tamper-proof or human-identity audit.
- Suspicious, detected, inconclusive, missing current evidence, policy mismatch and unqualified coverage block release. Even a synthetic legitimate-looking CLEAN record cannot be exported. Keep intent also blocks. Stale, altered, mismatched and unauthorized requests fail without receipt/evaluation. No item state transitions to REVIEWED/RELEASED, no source writes, no destination path or data export, no scanner activation.
- Actual release requires independently qualified coverage and a separately reviewed explicit per-item approval/publication design; no override added. Existing low-level state transition primitives remain internal and must not be exposed as authorization.

## Development evidence
8 new review tests, real RuntimeGuardian and SQLite, private file descriptors and synthetic scan records; 46 previous focused scanner tests passed again = 54 PASS. Tested all final state classes (including simulated CLEAN), distinct permissions, policy mismatch, stale/wrong-item, changed evidence, modified/replaced file, cancellation and Guardian revocation. Compileall PASS. No live scanner rerun, full pytest or CI claimed.

## Next gate
Run the focused suite locally at this exact revision. Then R6: review evidence schema, audit and operational regressions, broader isolated tests. Release remains blocked while coverage is unqualified; no deployment or merge to master.
