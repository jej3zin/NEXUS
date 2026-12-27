# NEXUS V1.2.8 R6 — Explicit physical ext4 semantic qualification

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
parent `2a3a6c21a0c1f1742c639450be7f95b50e7744dc`.

## Launcher R5c acceptance (owner-supplied)

996 passed, 1217 subtests passed in 32.99s. Real held source request;
controller SIGKILL, native pidfd exited, descendants collected in 0.022s.
No accepted vectors before crash; child approval audit, unchanged ledger,
released lease, prior-instance grants denied. Fresh grants and distinct
attempt restored complete fact-claim/fiction rankings on reopened metadata.
Exact model/engine/originals/checkpoints preserved. Group peak 349757440
bytes (333.5 MiB), tasks 30, zero swap, CPU 12826686 usec, wall 14.088s,
service 14.411s, collected, no OOM/ceiling events or live descendants.
Not physical ext4 or production. This does not qualify persistent vectors
or resume partial vector checkpoints.

## R6 scope and acceptance

- Extend only the existing native qualification scripts. Require paired
  canonical non-root mount and explicit ext4 UUID, writable mount, existing
  safe Library parent, capacity reserve and exact visible pinned device
  identity. Reuse V1.2.7 physical volume gates; no substituted discovery
  or temporary fallback when physical mode is requested.
- Select either source challenge or crash, each in its own unique private
  `Library/nexus-r6-semantic-<uuid4>` directory. Fixed generated sources
  only, separate private DBs, original and checkpoint identity verified.
  Never scan, reuse, delete or modify existing library data. Existing R5
  fixture modes remain available. Do not run as root.
- Two sequential native capped services: STOP/contender/stale-grant
  rejection and intentional synthetic metadata drift, then separate
  SIGKILL/lease/grant recovery and complete class-separated rankings.
  Original bytes/inode/size/mtime retained; ONLY the designated synthetic
  source ctime changes in the drift run. Record before/after stamps.
  No real corpus, persistent vector store, canonical memory or UI.
- Retain read-only digest-only evidence.json with source stamps/hashes,
  ledger and audit SHA-256, model/engine identities, rankings, mode, UUID,
  and negative-gate evidence. Revalidate mount, root and durable file
  checks, fsync files and directories; no symlink/hardlink dereference
  by retained-file digest helper. Retain failed private fixtures for
  investigation. Evidence written before outer artifact/cgroup cleanup
  is explicitly NOT a standalone service-success receipt:
  `service_completion_required=true`. Require final native and unit
  collection PASS for each mode. R7 independent retained-evidence audit
  and full backend regression remain separate.
- Preserve exact 2 GiB RAM / no swap / 100% CPU / 64 tasks / 120s unit
  limits and same sandbox and pinned artifacts. Do not broaden privileges
  on slow/failing disks. No production activation or master merge.

## Development evidence

Partial Python 3.12.16 workspace, not a full repository. Three changed
parent blobs and five unchanged dependency blobs checked against exact
PR SHA. Master compared with candidate base; identical at observation.
First retained-layout test revealed a shadowed fixture directory name;
fixed and revalidated. 67 focused tests passed on final code (0.930s).
Broad unittest regression immediately before final retained-file digest
hardening: 57 modules, 555 cases, 554 passed, one full-checkout skip,
zero failures/errors (22.913s). Final focused suite includes that
hardening. Three pytest-only scanner modules excluded (pytest unavailable);
no dependency installation. Real local filesystem, SQLite and crash
process tests; substituted mount and transport/cgroup for physical
layout tests; no native Ollama or physical ext4 run in development.

Launcher: explicit authorized backed-up volume, verify ext4, exact UUID,
read/write and available capacity; run full library pytest and then
`qualify_library_semantic_native.py --models-dir /var/lib/ollama
--source-challenge --data-dir <mount> --expected-uuid <uuid>`, repeat
with `--source-crash`. Collect both evidence paths/digests and logs.
Rollback: discard draft changes; do not remove retained evidence
or touch existing library without owner authorization.
