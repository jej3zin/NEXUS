# NEXUS v1.2.5 — Persistent seeding and reseeding (R1)

Owner authorized advancing after PR #148 integration on 26 Dec 2026.
Base: master merge 9c615e1deb4bdab5525f922e6de2028b6f8a84d4.
Branch: feature/v1.2.5-library-seeding.

## Baseline and scope

V1.2.4 experimental acquisition integrated after Launcher R7f1 (716
tests, 445 subtests, FastAPI 0.165.0) and both pre-merge CI workflows
succeeded. Merge tree identical to the approved candidate. Owner deferred
physical ext4 acceptance because the selected mount was read-only; this
is still a gate before production use. No public network transport,
positive CLEAN coverage, release, automatic upload, deployment or
production acquisition authorization was established. Post-merge
workflows were queued at integration and still require follow-up.

Derived from LIB-23/24/25 in docs/NEXUS_LIBRARY_MASTER_SPEC.md. This
branch is an experimental foundation, not a license to redistribute
any file, to grant external network access, to scan private directories,
or to deploy. Preserve offline default and explicit per-plan
redistribution and upload authorization independently of acquisition.
Original bytes remain untouched; never treat title, catalog similarity,
torrent metadata or absence of scanner detection as binary identity
or permission. No seeding from quarantine. No public trackers, peers,
DHT, PEX, LSD, port exposure, or unreviewed native dependencies.

## Ordered work and acceptance

- R1: pure lifecycle, exhaustive denied edges, restart/reverification
  contract, static and actual route boundary regression. No I/O,
  persistence, or Guardian changes.
- R2: persistent bounded plan queue and policy/provenance references.
  Independently authenticated authorization for exact content, audience,
  expiration and limits; deny missing or stale permission. Do not
  automatically enable plans after process restart or configuration change.
- R3: matching exact catalog candidate and read-only pinned file/volume
  handles, SHA-256 and all authorized torrent piece hashes. Reuse bounded
  metainfo/verification primitives where qualified. Unsupported layout,
  changed inode or bytes, missing volume, root-device alias, quarantine
  and unknown/inconclusive security or license evidence block. Avoid
  duplicating files or modifying originals; never infer redistribution
  rights from a title, hash, or torrent.
- R4: authorized synthetic upload adapter, using only controlled generated
  fixtures and isolated peers; bind exact upload permission, byte,
  rate, concurrency and duration ceilings to verified object. Wrong
  request/peer, over-limit or revoked job must not publish bytes;
  separate challenge for unauthorized upload. Public broker and exposure
  remain disabled unless separately reviewed and authorized.
- R5: persistent checkpoints, crash-safe recovery and explicit restart
  with fresh volume/file/security/license/permission verification.
  Review the existing acquisition queue/relay/sandbox before using
  any shared components; no acquisition upload gate weakening.
- R6: resource bounds, no residual worker/leases, controlled negative
  and positive fixture cases, no altered original, Guardian audit
  and exact resumed progress. Preserving open rare assets is advisory
  prioritization only, never an authorization bypass.
- R7: full regression, independent local qualification, physical ext4
  when authorized and available. Review public exposure separately;
  no general-purpose sharing or production release implied.
- R8: frozen candidate, CI, owner acceptance/integration and post-merge
  validation. Record unresolved production gates rather than declaring
  them qualified.

## R1 contract

PROPOSED -> VERIFYING -> VERIFIED -> SEEDING. The VERIFIED edge is
a future trusted workflow's report of exact-byte, storage, security
and redistribution eligibility; state values are not evidence or
authority. Only START_AUTHORIZED from VERIFIED can enter SEEDING;
the future controller must prove fresh network/upload approval and
runtime admission before the event. PAUSED and INTERRUPTED must
re-enter VERIFYING, never directly SEEDING. Recovery of persisted
VERIFYING/VERIFIED/SEEDING requires reconciliation and interruption
before fresh verification. BLOCKED/FINISHED/CANCELLED terminal;
new plan identity for new sharing. Rate limits, durable task state,
metadata matching, licenses, actual Guardian gates, security evidence
and native adapter are deliberately not implemented by this contract.

Boundary regression extends the V1.2.4 route inventory to forbid
seeding/reseeding path segments and seeding module endpoints/imports
from ordinary runtime code. No production endpoints or grants added.

## R1 development verification

Python 3.12.16: four focused tests (72 state/event pairs, invalid
types, sole start edge and pause/interruption path); broader local
unittest regression 275 executed, 274 passed and one skipped (actual
Foundation app unavailable in partial checkout); three pytest-only
modules excluded as in V1.2.4 local development. Python 3.13.5:
four focused tests passed. Changed Python files compiled. No I/O,
external peer, physical disk write, or upload was exercised by R1.
Operator full pytest and CI remain acceptance gates; no runtime
production behavior changed.
