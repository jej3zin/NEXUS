# NEXUS V1.2.8 R2 — Exact synthetic embedding evidence and cosine ranking

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
master base `2268e8b91a0df29f9a06680280243dcbc246fdf1`. R1 parent
`4ee9f584aa9470e6fc4304cddcf50ca1ae46b97a`. Owner Launcher R1 transcript:
937 passed, 1104 subtests passed in 34.16 s, PASS. No live activation.

## Changes and acceptance

- `library_knowledge_semantic_rank.py`: rederive R1 intent from sources and
  exact query, then generate one query request and one request for each
  eligible occurrence. Each binds profile, plan, full input digest and
  role/occurrence provenance; source duplicates retain individual identity.
- Pure capture and ranking only. Complete exact collection of vectors is
  required before ranking; no partial answer, fallback or silent clipping
  of inputs. Request order is irrelevant; rank ties use job digest/ordinal.
  Reject missing/duplicate/extra requests, stale intent, substitutions,
  mismatched vector bytes, dimensions, nonnumeric/boolean, nonfinite, zero
  or out-of-bound values. Input must be a bounded tuple. Binary64 big-endian
  bytes define vector digest (numeric ints convert to floats). Use existing
  `knowledge_chunks._vector` after scaling by max magnitude to avoid
  subnormal norm error, `fsum` for cosine and clamp numeric error to [-1,1].
  Include signed similarities, no unqualified semantic relevance threshold;
  fixed corpus and result limits from R1. Query text, source content and
  vectors are absent from returned hits; evidence digest binds all supplied
  requests and vectors, including unreturned hits. Monotonic 5-second
  deadline (as existing ranking policy) and cooperative cancellation; no
  result on failure. This is not an inference authenticity check: a forged
  vector with a recomputed digest can still be a well-formed claim.
- `test_library_knowledge_semantic_rank.py`: seven synthetic tests, including
  stable cross-source ordering/class separation, model/query/plan drift,
  vector and evidence mutation, known cosine and negative scores, zero,
  NaN/Inf, bool, oversized int, binary64 extremes, cancellation and timeout.
  All evidence is unverified and review-only. No model executed.

R3 must independently authorize source eligibility, exact inference intent,
profile/model admission and publication; recheck durable ledger and pinned
canonical records before sending exact inputs, and bind validated output to
one trusted model attempt. No silent token truncation; verify input bounds.
R4 qualifies actual offline inference. No production routes, permissions,
DB schemas, indices, services, memory writes or real library access changed.
Rollback: discard isolated candidate branch; no migration or live effect.

## Development evidence

Python 3.12.16 partial workspace; Git blob identity confirmed for R1 plan,
canonical normalization, reference and roadmap files against parent.
Focused semantic unittest suite: 11 passed (0.024 s, including seven new
R2 cases). Regression: 51 unittest modules, 499 cases, 498 passed and one
skipped (full application checkout unavailable), zero errors/failures,
21.455 s, exit 0. The three pytest-only scanner modules were explicitly
excluded because pytest is unavailable in this workspace; no dependency
installation attempted. Physical/native inference and full pytest not
executed here. Next: exact candidate Launcher full library pytest and CI;
retain draft, do not merge or activate.
