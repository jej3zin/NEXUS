# NEXUS V1.2.8 R1 — Dormant bounded library semantic intent

2026-12-26, continuation of the approved V1 library knowledge work. Base
master `2268e8b91a0df29f9a06680280243dcbc246fdf1` (PR #151). Both
post-merge push workflows NEXUS validation (51993068466) and NEXUS
Foundation (51993068417) completed successfully. Comparison with homologated
head `b165b1c69d25d90a3d4a1697b21d56b8086d80e9` showed no changed files.
Launcher R7: 3976 passed, 34 opt-in skipped, 2 warnings, 1085 subtests;
independent retained physical ext4 evidence passed. These are base results.

## Reconciliation and proposed scope

V1.2.7 already has bounded class-separated lexical search, exact occurrence
provenance and independent reference approval. The original V1.2.7 roadmap
identified semantic retrieval as a remaining stage; no production activation
or automatic canonical publication was included in the merge. Continue that
existing work rather than add a new cognitive concept. Keep the canonical
memory store and lexical fallback unchanged.

`knowledge_embedding_settings` already validates a local candidate provider,
model, exact model digest and context. This is a preference contract, not
permission or artifact proof. `knowledge_chunks`, `knowledge_global_rank`,
`knowledge_chat_semantic`, and the routed embedding runtime implement bounded
canonical vector handling and approved-only chat retrieval. They do not
establish eligibility, class separation or provenance for an unimported
library source. Reuse existing normalization and admission primitives;
do not write library vectors into canonical memory tables, add a second
persistent index, or automatically import material.

R1 implements a pure plan (no I/O, grants, provider invocation, DB or UI).
It reuses exact V1.2.7 batch selection and source/classification/job checks,
including the existing query syntax/size limits; it does not run lexical
ranking. It binds the original query via the selection digest, approved-intent
model metadata (not actual approval), context, dimensions, purpose, result
limit, algorithm version, and each ordered occurrence and checkpoint digest.
The plan is deterministic under source ordering. Duplicate/stale source
claims, verified-fact purpose, empty and oversized selections are rejected.
Conservative proposed R1 limits: up to 4 explicit sources, 16 eligible
occurrences, 2048 vector dimensions, max 10 returned hits (existing limit).
No silent clipping of the selected corpus. A digest is not a receipt,
proof of model identity or permission to read source bytes. The plan can be
constructed offline, without loading a model or accessing any source file.

## Next gates (not yet implemented or qualified)

- R2: pure bounded vector evidence validation and deterministic ranking;
  reject stale/duplicate/missing/malformed/zero/nonfinite vectors, mismatched
  dimensions, model or inputs; return digest-only hits, not snippets or truth.
- R3: exact independent Guardian authorization for inference, selection and
  source access; recheck complete durable source checkpoints and source bytes;
  bounded ephemeral vectors, deadline/cancellation/epoch and publication check.
  Reconcile existing resource admission and provider contracts before adapter.
- R4: pinned offline embedding artifact/runtime qualification with synthetic
  fixtures, no public egress or active Ollama changes; measure resource usage
  on Launcher hardware. Test semantic quality on fixed independent examples,
  including negatives and classes; similarity is not factual confidence.
- R5: crash/cleanup, contention, drift, STOP and negative gates; physical
  synthetic ext4 end-to-end and full backend CI; owner review before merge.

No production routes, grants, inference, real upload or canonical memory
writes; no access to private library data. Portuguese ASR remains unqualified.
Limits and later adapter choices are proposed, not independent homologation.
Rollback: discard isolated candidate branch; no migrations or live effects.

## Development evidence

Partial workspace (not Git checkout), Python 3.12.16; exact Git blob match
against base for the seven inspected source/embedding dependencies. Four
new focused unittest tests passed (0.008 s). Broad unittest discovery ran
495 cases with three import errors because pytest is unavailable, one
skip (full app checkout unavailable). Explicitly excluding the three
pytest-only scanner modules, 50 modules ran 492 tests: 491 passed, one
skipped, zero errors/failures (21.694 s). The fixture scripts exercised by
these tests are simulated; physical ext4 and real inference not executed.
No package installation attempted. Full pytest suite and CI at candidate SHA
remain required. No production activation or master change authorized.
