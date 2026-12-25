# V1.2.2 — Library catalog

Status: implementation plan; not homologated.

Base: V1.2.1 volume safety foundation (e3ed1c7c1cc63efe52646323dfb84c7f28825acd).

## Stages

- R1: reconcile canonical architecture and existing SQLite migrations; define catalog identity and provenance.
- R2: bounded read-only traversal through pinned volume handles; reject symlinks, special files and nested mounts.
- R3: incremental metadata and SHA-256 streaming; detect changes during hashing; no automatic deletion or deduplication of originals.
- R4: transactional SQLite catalog, resumable batches, missing versus disconnected state; no catalog deletion on unavailable volume.
- R5: explicit Guardian permissions, revocation and bounded resource budgets.
- R6: regression tests, interruption and mount replacement cases.
- R7: CI and physical acceptance on ext4 and exFAT.

## Safety boundaries

No source writes, execution, network acquisition, content ingestion or production deployment. Catalog writes only to explicitly configured application state. File hashes identify candidate duplicates, not permission to delete. Volume observations are not authorization tokens. Persistent configuration and monitoring remain prerequisites for autonomous operation. Mount checks reduce races but do not guarantee immunity to all mount changes. Do not follow symlinks or trust filename extensions as content validation.
