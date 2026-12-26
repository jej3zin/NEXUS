# NEXUS v1.2.5 — R2 bounded persistent seeding intent

Parent 50a96561a815f713b61f546802b62d5588661bd8; draft PR #149,
feature/v1.2.5-library-seeding. Baseline operator log (26 Dec 2026):
R1 full Launcher pytest 720 tests and 533 subtests passed in 18.91 s.
Production activation or upload was not performed.

## Scope

Separate dedicated SQLite schema NXSE v1, exact schema validation, no
migration of acquisition/production databases. Bounded FIFO queue and
pagination, immutable request identity and per-ID idempotency, revision
CAS and atomic history; reserve a final revision for safe interruption,
block or cancellation. No automatic scheduler, replay or worker launch.
Metadata-only operations use existing Guardian publication transaction,
durability and private DB identity checks; recovery takes existing
exclusive cooperative directory lease and checks DB directory binding.
The file database must use synchronous FULL or above, persistent
journal mode and <=250 ms busy timeout; no live DB copy. This is
cooperative ownership, not attestation against malicious same-UID
processes or a replaced trusted controller.

Each plan specifies exact expected content SHA-256 and byte size,
metainfo SHA-256, opaque rights, policy and audience references, and
byte/rate/duration/peer/expiration bounds. These are expected references,
not independently verified content, actual audience, evidence of
license, or a released item. Experimental ceilings: 512 KiB content,
2 MiB total upload budget, 1 MiB/s requested rate, 120 seconds runtime,
one peer, at most 24 hours intent lifetime. Positive finite settings
only. These ceilings bound what can be proposed, not a production
profile or actual network enforcement.

Separate PLAN, READ, CONTROL, RECOVER actions and the
REDISTRIBUTION approval-required action have no default grants. Trusted
controller issues the existing Guardian one-shot, monotonic-expiring
approval for the versioned digest of the entire immutable intent.
Enqueue requires explicit PLAN allow plus this independent approval
even on an idempotent retry; unconditional REDISTRIBUTION allow,
foreign network/acquisition approval, missing or stale tokens and
changed intent are refused. Token is consumed before final DB lease;
failure requires fresh approval. Cancellation, Guardian epoch and
plan expiration checked again before publication; publication is
serialized against STOP. Absolute plan expiry is a bound subject to
host clock, not a durable grant; a later verifier/worker must establish
new authorization and enforce elapsed runtime independently.

The stored row is PROPOSED only; persisted rights digest records the
operator's intent reference, not proof of permission to redistribute.
No approval token, paths, URL or payload stored. No VERIFIED,
START_AUTHORIZED or FINISH metadata event available; control cannot
start or resume active workers. Restart does not restart network
activity. Requires independently qualified file/volume, actual
rights and security evidence, and fresh upload/network approval
before future execution. R2 does not resolve licenses, attest
signatures, accept private directories, expose an API, grant
permissions, or transmit any bytes. No weakening of V1.2.4 relay.

## Acceptance

Real temporary SQLite and RuntimeGuardian tests on both Python
versions cover immutable digest-bound approval for every configurable
field, expiration including during final transaction, one-time token
replay and new Guardian instance, independent permissions and
unrelated network/acquisition grants, revoke/cancel before publication,
restart, FIFO limits, CAS, blocked active control, recovery lease and
directory identity, strict schema, FULL synchronization and persistent journal requirement, rollback
and reserved final revision. Full library suite on Launcher is next;
R3 then binds exact read-only content and torrent metadata without
any upload. Physical ext4 and production qualification gates remain
pending as explicitly deferred at V1.2.4.

## Development results

13 focused tests passed on Python 3.12.16 and 3.13.5. Broader
partial-workspace unittest regression: 288 executed, 287 passed,
1 skipped on Python 3.12.16; 284 passed, 4 skipped on Python 3.13.5
(28 modules; three pytest-only modules excluded). Skips concern the
full application route table and, on Python 3.13, unavailable FastAPI
fixture dependencies. Changed Python files compiled. The full
Launcher checkout must exercise all route and library tests. No
new qualification of real network or disk target.
