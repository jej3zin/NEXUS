# NEXUS V1.2.8 R7 — Independent system-fixture evidence audit and freeze gate

2026-12-26. PR #152 (draft), branch `feature/v1.2.8-library-semantic`,
parent `b68de6a1e256db24b80483a70c01247cd4fc4891`,
base `2268e8b91a0df29f9a06680280243dcbc246fdf1`.

## Owner-supplied R6a acceptance

Launcher: 1003 tests and 1231 subtests passed in 34.62s at parent SHA.
Both actual native system ext4 runs passed under the original capped unit;
the external HDDs remain disconnected by owner decision. The storage
discovery adapter remains synthetic, not an accepted external volume.

| Mode | Evidence SHA-256 | Peak bytes | Tasks | Swap | Wall / unit seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| STOP/drift | 16e033dd0862f9fbab2da6c2eb2bf7a7816caf4d753143f7730a1d5403e1aa71 | 356536320 | 31 | 0 | 22.619 / 22.903 |
| Crash | fa32a604d23695432ae4ac04c77b0359b313bcc0ba24dd2a4fc03a608d5edd52 | 354562048 | 31 | 0 | 14.553 / 14.824 |

Both logs confirm model/engine preservation, no ceiling/OOM events,
no live descendants, collected systemd unit/cgroup. Crash cleanup 0.023s.
STOP, contention, old grants, drift rejection, fresh ranking, exact original
bytes and retained checkpoints evidenced. Owner confirmed script PASS.
Only fixed synthetic corpus; no production or external physical ext4 claim.

## R7 implementation and audit scope

- Added independent read-only audit script for exact R6a retained system
  fixture, original evidence digest supplied from completed service log,
  explicit UUID, private generated account directory, no symlinks/multiple
  links, bounded FD reads, nonblocking directory lease and final visible
  tree recheck. Uses existing pinned volume checks and read-only helpers;
  no existing user corpus, model inference, Guardian creation, DB mutation,
  migrations, publication or cleanup of retained evidence.
- Independently regenerate canonical fixed records, exact original source
  claim and classifications, two jobs and five checkpoint identities per
  fixture; drift original ctime comes from hash-bound manifest, final
  stamps from disk. Recompute class-separated selection, semantic plan
  and every query/document request digest, validate exact hit provenance,
  finite ordered scores, negative ranking control and attempt distinction.
  Both logged manifests passed this pure recomputation in development,
  including matching their logged evidence hashes. Vector bytes were
  intentionally not retained; scores and vector/envelope hashes are
  recorded claims, not independently recomputed native inference.
- Deserialize bounded exact ledger and Guardian bytes in memory only,
  query-only SQLite, verify integrity, exact job/checkpoint rows,
  approvals and STOP/resume audit, no residual journals/STOP marker.
  Guardian records rejected approval as `approval_required`, not necessarily
  `deny`; local synthetic fixtures established the precise expected
  history and counts. This history records authorization checks, not a
  durable result publication receipt. Stamps and digests are rechecked.
- Reviewed comparison from base through parent: 54 commits, 35 changed
  files, no application router, migration, production config or UI change.
  Only existing backend modifications: internal reader captures and
  rechecks exact observation (volume, ancestors, source stat), reference
  helper optionally passes it through. No changes to their ordinary
  callers. New R7 files are audit/test/docs only. Existing dormant
  semantic runtime remains synthetic and review-only.

## Development validation

Partial workspace, Python 3.12.16. Three reused script blobs verified
against parent. Initial independent audit over-constrained invalid grant
event as literal deny; corrected using actual Guardian audit semantics
from both generated fixtures. Final focused: 72 passed, 1.218s.
Broad regression before final directory rewalk and fixture UUID test
cleanup: 58 modules, 560 cases, 559 passed, one full-checkout skip,
zero failures/errors (23.426s). Final focused includes those changes.
Three scanner modules require unavailable pytest; no dependency install.
Local real SQLite, filesystem, fork/SIGKILL, synthetic native transport
and mount/cgroup substitutions. Positive and negative audit tests cover
read-only snapshots, wrong external digest, altered hit with recomputed
manifest hash and wrong mode. Actual retained Launcher DB files not
accessible to development environment; independent audit and full backend
pytest on frozen candidate remain owner-side gates.

## Remaining gate and handoff

Run both audit commands with original evidence paths/digests on Launcher
and complete full backend pytest in private temporary HOME/XDG. No repeated
inference needed because R7 does not alter qualification/runtime code.
If those pass, record exact revision, counts/warnings/skips and audit
outcomes. External HDD native qualification remains deferred, not waived;
it remains required for external library-volume claims. No master merge,
production activation or release until explicitly authorized and required
checks satisfied.

Accelerated continuity: after this candidate is frozen/accepted, prioritize
reconciliation of existing Developer, Local CI, cognition/metacognition,
Model Router, Projects and Mission contracts (PQD-001). Goal: locally run
a bounded, approved development task in an isolated workspace with test,
diagnosis, correction, checkpoint/restart and human review, without cloud
dependency. Inventory existing capabilities before implementing; no
unapproved V2 expansion or auto-merge. This is a recommendation and
handoff, not an assertion of current autonomy or authorization to alter
protected policies. Bundle related changes and tests under a single
independent acceptance once their criteria are met.
