# NEXUS V1.2.8 R4b — Native synthetic ranking and sent-request revocation

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
parent `faa826231f5e11d7a9bd47a5c08b2580c4d72381`.

## Launcher R4a acceptance (owner-supplied)

980 passed, 1205 subtests in 32.68s. Native isolated Nomic embedding:
768 dimensions, exact Ollama 0.40.25 engine and manifest, vector SHA-256
`6a442a2ce1ea87c764cd61952087868201980c92368277ac6464fc1e3e395b91`.
Envelope SHA-256
`fe6c43d0c5dd97aa09b8916ef0de6badfa02b4159a7307c0d63764e6cbd3e248`.
Group peak 612544512 bytes (584.1 MiB), 30 tasks, swap zero,
2536708 CPU usec, wall 2.774s. Service success and collection; no
ceiling/OOM events or live descendants. No ranking or production qualification.

## R4b candidate

- Keep R4a default and exact wire contract. Opt-in `--ranking-fixture`
  sends four fixed synthetic Portuguese inputs through individually isolated
  native instances: a query, two related passages, one unrelated negative.
  Each response is exact-wire bound and validated before scoring. Use the
  existing vector normalization and signed cosine metric. Both related
  passages must strictly outrank the negative; ties fail. Scores are not
  confidence, and the small corpus does not establish general ranking quality.
- A fifth fixed request is sent and held before response read. Guardian STOP
  at the actual send marker must revoke the supervisor, collect the sandbox,
  and deny new attempts under the stopped and stale epochs. Require live
  worker membership during the challenge. This establishes sent-request
  revocation, not proof that inference was still computing exactly at STOP.
  No cancelled response accepted or vector published.
- Same pinned model, isolated loopback, strict fixed endpoints, read-only
  artifacts, 2 GiB/100% CPU/64 tasks/zero swap and 120s service cap.
  Additional STOP/resume permissions only in the private synthetic Guardian.
  No production permissions, active Ollama changes, persisted vectors,
  private library access, real data or master integration.
- Report synthetic comparison scores and response digests only, review
  required, general ranking and production unqualified. Full class-separated
  source integration, contention/crash/drift and physical ext4 remain later
  gates.

## Development evidence

Python 3.12.16 partial workspace; compared both original changed-file blobs
against exact candidate parent. 12 focused unittest tests passed (0.049s),
including five new cases for exact requests, positive ranking and STOP,
ties/unconfirmed STOP, independent STOP/resume permission and send-before-read.
Broad regression: 56 modules, 540 cases, 539 passed, one skipped (full
application checkout absent), 0 failures/errors, 24.046s. Three pytest-only
scanner modules excluded because pytest unavailable. No dependencies installed.
No native Ollama, kernel sandbox/cgroup or real resource/ranking test executed
in development. Full Launcher pytest and native fixture remain required:

`/usr/bin/python scripts/qualify_library_semantic_native.py --models-dir /var/lib/ollama --ranking-fixture`

Rollback: discard draft changes; no live state changed.
