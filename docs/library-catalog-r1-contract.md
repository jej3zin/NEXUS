# R1 — Catalog contract (2026-12-25)

Base: e3ed1c7c1cc63efe52646323dfb84c7f28825acd; plan 7454e3b612f3e22e6f073a30235c692087113a23. Scope: authorized V1.2.2 development, no deployment.

Reviewed AGENTS, README, AGENT-HANDOFF, Constitution, library master specification, volume primitives, schema.py, knowledge_sqlite.py and database_backup.py. Existing Foundation schema version is 20; migration and snapshot validation are coupled. Do not modify historical migrations or use the untrusted SQLite ingestion worker as catalog storage.

## Identity and lifecycle
- Location identity: configured volume UUID plus relative path encoded losslessly as filesystem bytes. No absolute path supplied by an untrusted caller. Case and Unicode are not normalized for identity.
- Content identity: SHA-256 plus byte size, only after complete stable read. Metadata fingerprints are hints, not proof of equality. Distinct locations remain distinct records, including hard links.
- Provenance: observed volume/location, scan generation, metadata and hash observation; license defaults unknown. No inference of permission from hash or filename.
- Missing only after a complete successful reconciliation of the authorized scope. Interrupted, partial, denied or disconnected scans cannot mark unseen records missing.
- No source writes or deletion. No parser, execution, network or knowledge ingestion in inventory.

## Storage decision
Use a dedicated versioned, rebuildable catalog SQLite database under explicitly authorized application state, not on source volumes. This avoids changing Foundation schema 20 in this stage. Separate backup/restore and schema compatibility tests required before runtime integration; existing Foundation backup does not cover this database. Use transactions and parameter binding; bounded batches; no silent recovery by deleting data.

## R2 gate
Implement a trusted internal bounded directory traversal primitive using pinned descriptors, no symlink following, mount ID checks on descendants, cancellation and explicit incomplete status. No API or default permission. Guardian gating is mandatory before exposing any scan. Persistent volume configuration and monitoring remain unresolved dependencies for autonomous scans.

Evidence: source review only; no runtime tests executed in R1. Next: implement R2 and tests in isolated branch. Rollback: revert branch commits; active installation untouched.
