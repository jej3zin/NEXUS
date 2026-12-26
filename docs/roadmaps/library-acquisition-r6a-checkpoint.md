# R6a — Durable exact-byte acquisition-to-quarantine handoff

NEXUS v1.2.4; draft PR #148; branch feature/v1.2.4-content-acquisition.
Parent 63221ec7345573d67bc85d748ec0393c942cdcf3.
25 Dec 2026 (America/Sao_Paulo).

## Implemented

- Guardian requires both library.acquisition.handoff and library.quarantine.stage.
  No default permission, service, network connection, release or endpoint.
  Both permissions and current epoch are required for each durable publication.
- Exact R2/R3 acquisition schema migration to v3 preserves jobs, history and
  partials. Dedicated quarantine DB link schema is explicitly initialized.
  Generic queue transition still rejects QUARANTINE_CONFIRMED.
- Bind current job revision, protocol, source/policy digest, expected size and
  SHA-256 to the existing checkpoint, pinned directory and exact partial
  inode/stamps. Read-only complete rehash; single-file torrent also verifies
  every piece hash against canonical metainfo. Multi-file handoff refused.
- Reserve the binding and physical destination identity in acquisition DB
  before staging. Persist VERIFYING with the intent atomically. Partials cannot
  be appended after the intent, even following an interruption/requeue.
- Reuse existing quarantine staging copy (fsync and isolated object). The
  source binding and unique job-to-item link are committed together with the
  quarantine metadata. Independently read back stored object SHA-256 and size.
  Confirm the link and receipt in acquisition DB in the same transaction as
  transition to QUARANTINED. Object begins PENDING, not CLEAN or released.
- Separate DB transactions intentionally form a resumable sequence, not an
  asserted atomic cross-database commit. A process exit after quarantine commit
  leaves VERIFYING, and fresh authorization rechecks the partial and linked
  quarantine bytes before confirming the same item. If an object is published
  before its metadata transaction commits, an isolated orphan may remain;
  reconciliation is advisory, not automatic deletion/release. Cancellation
  before confirmation leaves bytes and intent intact. Existing receipt retry
  rechecks bytes, identity and current link. Different target, corrupted
  object, changed partial, stale revision or missing permission fails closed.
- Concurrent cooperative workers are excluded by the acquisition DB, partial
  and quarantine directory leases. Equal content from different authorized
  jobs is intentionally staged as separate pending items; SHA-256 is not
  evidence of safety and no cross-job physical deduplication is enabled.
  Idempotency is per request; no automatic storage reclamation.

## Evidence

Python 3.12.16 and 3.13.5 each passed 197 targeted library unittest cases,
including 13 new handoff tests. Tests exercise real loopback HTTP transfer
to durable partial to real quarantine, exact single-file torrent piece
validation (synthetic input, not native engine), distinct equal-content requests,
permissions, contention, stale/wrong checkpoint, destination replacement,
tampered copy, cancellation, Guardian revocation/recovery/requeue, process
exit via fork immediately after quarantine commit, same-receipt reopen,
and exact v1/v2 migrations. Only physical-volume discovery is substituted.
Three pytest-only modules excluded from local unittest run; full CI pending.
Real ext4 operator harness compiles and refused the cloud's unsupported
filesystem; physical mount behavior not yet validated.

## Boundaries and next acceptance

This is an internal single-item fixture workflow. Source and policy are the
existing immutable fixture records, not production public network provenance.
Trusted controller owns all DB connections and directories, and all writers
must honor leases; this is not protection against arbitrary same-UID/privileged
mutation, unplug or hardware failure. Physical FS identity changes may require
supervised recovery. Full physical deduplication, multi-file independent
handoff, end-to-end native transport-to-job binding, crash before metadata
link, production resource limits/broker, and actual scanner invocation for the
newly staged object remain separate work. No external network or release.

Operator: run targeted and full library test suite on Launcher Python 3.12.
For actual pinned filesystem qualification, explicitly choose an existing
writable directory within a separately mounted ext4 data volume (root disk
refused). This script creates and removes only its own private synthetic
temporary fixture directory, does not use network/sudo or touch other files:

    python scripts/qualify_library_acquisition_handoff.py /absolute/data/dir

Expected R6a PHYSICAL HANDOFF PASS. The native worker's job binding and full
transport-to-quarantine integration are the next stages; no merge/deploy.

## Operator receipt

Launcher at exact ca8fd93e2abae709daf84203aa68a789802bd2f5:
Python 3.12.16 full library pytest suite: 642 passed, 337 subtests passed,
1 collection warning (TestGuardian is a helper with an explicit constructor),
11.92 seconds. Marker R6a PASS. Both CI workflows succeeded:
NEXUS validation 51880630058 and NEXUS Foundation 51880630041.
Physical non-root ext4 discovery remains unqualified by this receipt.
