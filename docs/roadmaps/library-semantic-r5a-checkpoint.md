# NEXUS V1.2.8 R5a — Classified synthetic sources through native embedding

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
parent `58aa1b3c6b11d5670275d0402c104caa67a2c892`.

## Launcher R4b acceptance (owner-supplied)

985 tests and 1212 subtests passed in 35.05s. Four fixed Nomic embeddings
(768 dimensions, exact model and engine) completed. Cosine scores: unrelated
0.5888764904508543, related 0.6892590052820515, second related
0.7093403759755439. Both relevant passages strictly outranked the negative.
The query vector digest matched R4a exactly. Sent-request STOP and cleanup,
denial during STOP and after stale epoch, no cancelled response accepted.
Group peak 346095616 bytes (330 MiB), tasks 31, zero swap, CPU 8364423 usec,
wall 9.075s; service 9.395s, collected, no OOM/ceiling or descendants.
Synthetic ranking only, not general retrieval qualification or factual truth.

## R5a scope

- Opt-in `--source-fixture`, preserves R4a and R4b modes. Uses existing
  guarded source preview, independent exact source/classification approvals,
  durable occurrence ledger, semantic plan, coordinator, and wire contract.
  Reopens the SQLite ledger and requires complete provenance before inference.
- Two generated JSONL sources, five classified occurrences (three fact
  claims, two fiction). Same exact record bytes intentionally occur under
  different source/ordinal/class claims. Separate plans, fresh approvals and
  native requests for both classes, never mix their hits. Require exact
  coverage and matching checkpoint/occurrence evidence. For fact claims,
  both related passages must outrank the unrelated one with no tie.
- Exact canonical JSONL bytes (not extracted or rewritten text) are passed
  to the existing fixed-input sandbox. Three additional allowlisted request
  bodies only; the original R4a query remains unchanged. No arbitrary source
  transport, external network, active Ollama changes or raw vector printing.
  New temporary synthetic root only; volume discovery is explicitly
  substituted, no physical ext4 claim. Same pinned artifacts and cgroup,
  per-plan 60s deadline, no retry or persistent vector index.
- Require admission/cleanup before publication, exact original bytes and
  inode/timestamps, identical ledger bytes after both searches, SQLite
  integrity, Guardian audit and no residual lease/transaction file.
  Outputs report digest-only provenance, scores and response hashes.
  Source eligibility and decisions are private synthetic grants, not
  production permission. No new persistent index, canonical memory or API.
- Remaining R5 gates: native source-integrated STOP and source drift during
  inference, contention/abrupt crash recovery, physical ext4 and full
  backend/CI. No general ranking, verified-fact or production qualification.

## Development evidence

Partial Python 3.12.16 workspace; six inspected dependency blobs and prior
native script blob verified against parent. Initial synthetic execution
rejected the expected digest because canonical JSONL includes the JSON object,
not just the inner text. Fixed the allowlisted exact request and retained
canonical identity checking. Four new focused cases plus existing semantic
suite: 56 tests passed (final run 0.600s). Broad regression before final
service-branch cleanup: 57 modules, 544 cases, 543 passed, one full-checkout
skip, zero errors/failures, 24.133s. Three pytest-only scanner modules excluded
because pytest unavailable; no dependencies installed. Native transport and
cgroup mocked for new development tests; actual local source reads, temporary
SQLite and Guardian operations exercised. Native inference with canonical JSONL
and full Launcher pytest remain required.

`/usr/bin/python scripts/qualify_library_semantic_native.py --models-dir /var/lib/ollama --source-fixture`

Rollback: discard draft changes; no active-state modification.
