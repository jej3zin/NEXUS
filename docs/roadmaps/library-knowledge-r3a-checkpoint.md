# V1.2.7 R3a — Exact per-occurrence evidence classification and review
Parent b2382ce7d1c786198975e96668acdf63161e17c9, PR #151 draft, base master
6e0861ab6b5c24ee2c80722675d70c91ec4a6b7b. Launcher R2b exact parent:
893 passed, 984 subtests, 28.88s. Parent CI observed in progress.
No current physical qualification or production activation.

## Contract
Explicit class per original ordered record occurrence:
fact_claim (unverified factual assertion), hypothesis, opinion, fiction,
unknown (also use for uncertain/mixed content until finer segmentation).
Culture/domain are separate topics, not truth classes. No verified-fact
enum is present. Every occurrence must be classified; empty, reordered,
foreign digests, wrong ordinals, omitted entries, arbitrary labels and
oversized plans fail. Duplicate text occurrences remain distinct and may
have distinct context labels; do not silently merge incompatible labels
when canonical deduplication is integrated. Exact preview identity,
source SHA, batch SHA and ordinal/digest/class list form versioned
classification plan digest. Content cannot self-declare its trust level.
No automatic model inference, semantic detection or factual adjudication.

Separate prepare and one-use independent exact-plan classification review
Guardian actions; require explicit approval policy, digest and epoch;
missing/stale/reused approval and cancel fail closed. Receipt indicates
review of category labels only, not verification of facts or publication
approval. All classes still require content review. Reference routing
proposal requires explicit purpose and exact plan identity. Claims,
hypotheses, opinions, fiction and unknown routed separately; verified
facts returns no candidates. This is a pure selection contract, not
connection to production search or chat; no exposure of record content.
Preview and receipt are controller data, not bearer authorizations. R4
must bind durable review to guarded source revalidation and independent
source eligibility before any staging. R5 must enforce class-specific
reference presentation on actual approved canonical retrieval; no generic
bypass of the library-specific policy. No new memory DB, routes, default
grants, model or dependencies. Existing canonical ingestion untouched.

## Tests
Python 3.12.16 partial workspace: 26 focused unittest methods PASS
(7 R2a, 11 R2b, 8 R3a). Tested exact coverage and duplicate occurrences,
class-separated routing, source self-claims ignored, no verified facts,
source/plan/class substitution, invalid bounds, explicit permission,
one-use review, revoke/cancel and fail-closed policy. Boundary suite:
8 collected, 7 passed, 1 skipped actual full app unavailable. Syntax
compiled. Broader unittest: 47 modules, 456 collected, 455 passed,
1 skipped in 20.671s; three pytest-only scanner modules excluded because
pytest absent. Deliberate negative fixture printed R7e FAILED but suite
passed. Launcher full library pytest and candidate CI pending.
R3a no persistent classification store and no facts promoted; next
R4a durable provenance and checkpoint, then guarded classification
handoff integrated incrementally. No real/physical data access.
