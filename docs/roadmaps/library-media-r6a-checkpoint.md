# V1.2.6 R6a — Bounded review-only translation checkpoint ledger

## Independent Launcher evidence (R5c1)
Owner reported successful native run at
5d850c469e7b71f595f3e67608686cce9bcf561b on 2026-12-26.
Exact V2 manifest 0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0;
engine 92e85c8012ef899c95982303044976c131c238a85374e587c1b75dd4008b5af3.
Verified named tag and all referenced digests; private loopback, no GPU
or capabilities. Two synthetic cues preserved times, names, numbers
and glossary without advisory flags:
- 1000–5000 ms: Read the book, Alice. / Leia o livro, Alice.
- 5000–9000 ms: The train leaves at seven. / O trem sai às sete.
Both translations read correctly in PT-BR; this is a two-cue observation
only, not independent general language/semantic qualification.
Source 4eac9865613515f1516c54dc30fcdd4a30eeab108dd3c2e671691f2be527c4d9;
wire 9a7d1fa9c0c0399f70c7fedfeaacf3f827d8380ddafb2d39b36fac1dd69c915c;
envelope 26ad77bbf6e2025a2e7d3851eddf02007587c36636909cddf64b57a0660bb59c;
output 37b53aa2b9ba095b3884ac939aa69b6cec1d25568da4062ae797f6cd3d729000.
Inference 72.856s, group wall 83.12s, CPU 81.848155s, peak
4433874944 bytes (~4.13 GiB), tasks peak 30, zero swap.
Limits 5 GiB, 100% of one CPU, 96 tasks. No OOM/ceiling event,
engine and model unchanged, service and cgroup collected.
R5c structure/resources PASS, review required, production false.
Prior ASR automatic and known-PT qualification failures preserved.

## R6a scope
Deterministically partition the existing bounded source (16 KiB,
24 cues) into contiguous groups of at most four cues; reduce group
size when necessary to satisfy the unchanged R5b wire budget.
Reject a cue that cannot fit. Reindex only the batch-local request;
retain source hash, absolute times, original ordering and exact
global cue mapping. Plan ID hashes full request and ordered wire IDs.
No cross-batch context or quality guarantee.

Dedicated private SQLite test ledger with independent Guardian create,
checkpoint and inspect gates, no production grants. Each accepted
complete envelope and digest plus revision commit atomically.
Replay validates prior ordered checkpoints against reconstructed
exact requests, detects missing/changed data, rejects stale or
out-of-order writes. No partial candidate returned; complete
review reconstructs exact original cue identities and timing plus
advisory flags. No raw source or glossary persisted by this module;
bounded raw envelopes DO contain model responses (and potentially
model context tokens); intended only for a trusted private synthetic
DB, not logs, public APIs or production storage. Maximum 16 jobs,
24 envelopes per job, 128 KiB per envelope. Retention and private
DB path/configuration remain controller work. Digest checks detect
inconsistency, not an adversarial DB rewrite or authentic inference
proof. Controller status and wire binding are claims as in R5b.
SQLite atomicity tested with abrupt process exit, not power loss.

No model call, execution lease, real media, scanner change,
sidecar publication, new downloads, active configuration, routes,
master merge or production activation. Next R6: bind worker/queue
admission, resource and revocation evidence to this checkpoint
contract before isolated native multi-batch qualification.

## Development verification
23 translation unittest methods passed on Python 3.12.16 and 3.13.5
(includes eight new checkpoint methods). Real temporary SQLite
reopen, exact reconstruction, independent permissions, Guardian
STOP before commit, rollback on cancellation, independent stale
connections, corrupt sequence and digest, capacity, and subprocess
abrupt exit before commit followed by exact resume. No live inference.
Partial regression on Python 3.12: 40 modules, 409 collected,
408 passed/1 skipped (full Foundation app absent), 19.913 seconds.
Three pytest-only modules excluded because pytest unavailable in
development: scanner_input, scanner_snapshot, scanner_workflow.
Expected negative-path R7e diagnostic not a test failure.
Launcher full library regression remains required. Rollback by
reverting only new module/tests/checkpoint; no production schema
migration or changes.
