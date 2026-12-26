# NEXUS V1.2.8 R3a — Guardian-gated synthetic semantic worker

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
master base `2268e8b91a0df29f9a06680280243dcbc246fdf1`. R2 parent
`269fc98161e0544eda2e787280dd90eaf0eccfe9`. Owner Launcher R2 transcript:
944 passed, 1134 subtests passed in 31.88 s, PASS. No live activation.

## Reconciliation and contract

Existing canonical `routed_memory_vectors.run` uses `models.read`/`models.embed`/
`resources.read` through model-router admission, guarded provider calls and
shared generation lock; it assumes memory permissions/store and its callers
may truncate input. It is not a library source eligibility or native artifact
verification interface. Reuse the existing Guardian and resource action
names; keep this fixture controller separate from canonical memory writes.
Existing library translation worker provides a cooperative trusted-runner
pattern. Native admission and model verification remain separate gates.

- New `library_knowledge_semantic_worker.py` is internal and fixture-only;
  no route/import by production, model invocation, network or permission
  change. Independent selection, inference, digest-result approvals, each
  exact to request set/profile/query/budget; fresh eligibility approval for
  every selected source. All three intent approvals are consumed before
  admission, not proof of inference or permission to expose content.
  Default deny for new actions, and explicit model/resource read/embed
  permissions required independently. Publication is also separately allowed
  and revalidated under Guardian's epoch lease.
- Reuse the private durable ledger and cooperative directory worker lease.
  Complete exact checkpoint chains must match before admission and before
  runner invocation, and again before returning any ranking. Reuse pinned
  read-only source observation and canonical record revalidation. All selected
  sources must validate before any input is handed to runner. Only requested
  class occurrences plus query are handed off; no snippets, nonselected
  records, automatic reference authority or memory writes in output. These
  are sequential exact observations, not a simultaneous filesystem snapshot
  or guarantee of later source availability. No source change or truncation.
- Trusted fixture context admission precedes payload reads and holds until
  runner cleanup; one random attempt identity binds request digests and epoch;
  wrong attempt or invalid evidence fails. Return only after normal cleanup,
  deadline, policy, cancellation, exact DB and checkpoint checks under
  authorized publication. No retry, partial result, checkpoint/DB writes
  (except Guardian audit), or persistent vector cache. STOP and STOP/resume
  invalidate results. Timeout (max 60s) and cancellation are cooperative,
  **not** a hard kill guarantee; callback and context must be trusted.
- Provisional fixture limits: 4096 UTF-8 bytes per input, also <= claimed
  context token number as a conservative byte restriction, 32768 aggregate,
  and R1 occurrence/dimension limits. Bytes are not a general tokenizer
  bound; R3b/R4 must establish exact token/context handling and no truncation
  for the pinned native model. A supplied vector and attempt digest are
  evidence claims only, not artifact or inference authenticity. Admission
  callback is not a native sandbox or proof of global resource enforcement.

## Development evidence

Python 3.12.16 partial workspace; exact Git blob matches verified for seven
R2 dependencies. Eight new focused tests passed (0.227 s) using real temporary
Guardian/ledger and synthetic runner, with fixture mount discovery substituted.
Tested independent approvals/replay, all action denials, incomplete/contended
ledger, denied admission, late source mutation, input limits, STOP/resume,
policy change, cancellation/deadline, invalid response and cleanup failure,
late checkpoint corruption, lease release, original DB bytes unchanged.
Regression: 52 unittest modules, 507 cases, 506 passed, one skipped (full app
checkout unavailable), zero errors/failures, 21.360 s, exit 0. Three pytest-only
scanner modules excluded because pytest unavailable; no package installation.
Native embedding, artifacts, production resource admission, physical ext4
and full pytest not executed here. Existing default-deny regression passed.

Next: Launcher full pytest on exact candidate; R3b reconcile native pinned
artifact profile, token handling and real bounded local resource admission
before any synthetic model run. R4 qualification remains pending. No master
merge, deployment, real model activation, or private knowledge access.
Rollback: discard isolated candidate; no migrations or live effects.
