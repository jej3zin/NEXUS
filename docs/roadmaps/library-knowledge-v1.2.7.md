# NEXUS V1.2.7 R1 — Library ingestion and search reconciliation
Owner authorized continuation on 2026-12-26 after PR #150. Base master
6e0861ab6b5c24ee2c80722675d70c91ec4a6b7b; both post-merge push workflows NEXUS validation and
NEXUS Foundation observed completed successfully. R8 Launcher:
3918 passed, 34 opt-in skipped, 2 warnings, 923 subtests; R8b physical
hash/SQLite evidence passed. No new live runtime, real uploads, production
media processing, or speech activation authorized.

## Existing implementations inspected at the base
Source inspection through GitHub exact-SHA file fetches and partial
workspace; code search returned no results and is not proof of absence.
No full checkout or real user data accessed.

| Existing component | Reuse and limits |
| --- | --- |
| knowledge_ingest, knowledge_formats, knowledge_sqlite | Existing bounded byte parser TXT/JSON/JSONL/CSV/XML/SQLite; 8 MiB input, 10000 records, 12000 chars per record, 16 MiB output. Reuse rather than create parser. Separate native format safety qualification remains necessary. |
| knowledge_stage, knowledge_batch_review, knowledge_import_api | Exact file and record digest preview; staging pending only; 100 record batch; independent review with exact proposal IDs/digests and atomic canonical memory publication. Replay deduplicates only within same source, retains distinct source provenance. Existing upload/page flow, not a library filesystem acquisition authority. |
| MemoryStore, LearningStore, AdvancedMemory | Canonical database, approval queue, memory lifecycle, explicit classification, revisions, relation, duplicate handling. Preserve single canonical corpus and do not bypass review or write to memories directly. |
| knowledge_upload | Existing bounded offset/size/digest upload and paging facility, not permission to scan private files or persistently resume an arbitrary library asset. |
| knowledge_import_reference, knowledge_retrieval, knowledge_review | Structured import dates/URLs/status are unverified claims; lexical matching, bounded excerpts and review suggestions. Approval and source metadata do not establish truth. |
| knowledge_index, knowledge_chunks, knowledge_global_rank, knowledge_index_runtime, knowledge_chat_semantic | Existing chunk cache, bounded refresh, SHA invalidation, embedding spaces and ranking; approved-only chat retrieval; local model selection and resource admission. Do not create second vector index. |
| knowledge_embedding_settings, knowledge_lineage, knowledge_preference | Revisioned local embedding choice, provider/model/digest identity, confirmed source lineage/preference; preference is not inference authority. |
| library_catalog, library_catalog_guardian, library_verified_hash, library_volume_handle | UUID-scoped catalog, observation identity (path/inode/size/mtime/ctime/hash), duplicate candidates, pinned volume and guarded reads. Catalog hash is not clearance. |
| library_quarantine_review, library_acquisition_scan, library_media_store | Preserve denied release and review boundaries; fixture sidecar output is not approved knowledge. An immutable sidecar alone does not establish source eligibility or semantic truth. |

## Gap and R2 contract
The inspected code already provides direct structured imports and knowledge
retrieval. The new work is a guarded, exact-source handoff from the library
to that existing pipeline, not another import API or memory database.
Start with small synthetic UTF-8 TXT and JSONL, reuse parser and manifest;
reject unsupported formats, missing/unknown eligibility and source mutation.
Require explicit allowed volume/root, exact byte identity, size and catalog
observation, separately authorized source eligibility and bounded read.
Use pinned FD/no-follow and cancellation/epoch checks; no automatic source
release, no reads of quarantine or arbitrary user directories. Keep source
bytes unchanged. No parser execution from file content; content is data.
Need exact durable provenance linking content, original asset and derivative
(if any), record identity/ordinal and batch digest; distinguish custody
verification from license and factual verification. Existing staging uses
source kind+file digest and collapses same-source duplicates; do not claim
it already preserves physical asset location or per-occurrence provenance.
Design bridge mapping and recoverable idempotent checkpoints before any
canonical writes. No cross-database atomicity claim without evidence.
Start in isolation; keep new permissions deny-default and no route/import
in production. Review existing generic approval paths before adding a
classification gate: an approved proposal alone is not a confirmed fact.

## Proposed staged acceptance
- R2: bounded asset read/preview and exact provenance identity; synthetic
  fixtures, stale observation, wrong volume/hash, symlink/FIFO, cancellation.
- R3: evidence classes (fact claim, hypothesis, opinion, fiction, unknown);
  classification is explicit reviewed metadata not model authority;
  fiction/unknown must not enter factual retrieval as verified facts.
- R4: durable checkpoint and exact source/batch/record provenance; independent
  eligibility and review, recheck source drift, idempotent replay and revocation.
- R5: reuse canonical lexical and semantic retrieval with verified provenance
  and visible source class; offline model identity and bounded resources.
- R6: deduplication and revision/update without silent overwrite, preserve
  distinct provenance, stale vectors and index rebuild; crash/recovery.
- R7: synthetic end-to-end physical ext4 plus measured limits, no private
  library access, no general semantic accuracy claim.
- R8: full backend/CI, audit, independent owner acceptance, authorized merge.

R1 is documentation-only reconciliation; no code changes, new tests, actual
source ingestion or runtime qualification in this step. Existing passed
tests belong to base and are not new R1 test runs. Next implement R2
on an isolated branch. No production grants, dependency changes, active
database migrations or master changes. Portuguese ASR remains unqualified.
