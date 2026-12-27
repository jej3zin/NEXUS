# NEXUS V1.2.8 R4a — First fixed synthetic embedding qualification

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
base `2268e8b91a0df29f9a06680280243dcbc246fdf1`, parent
`f895dabb412b50c2774279a241ae178b34b1c988`.

Launcher R3d1 PASS: 973 tests, 1201 subtests, 32.82s. Exact 2 GiB,
100% CPU, swap zero, 64 tasks; private FD mounts and loopback namespace;
synthetic Guardian STOP, new launch refusal and stale epoch revocation.
Group peak memory 120344576 bytes, tasks 4, job CPU 2002193 usec,
wall 2.042s; service 2.357s, peak 114.7M, collected. No inference.

## Scope

- New standalone native qualification script composes the exact R3d
  sandbox command (no R3d file changes), reuses all pinned mounts and
  inside checks before Ollama startup. Adds only the fixed R4a worker
  and an empty legacy manifest directory. Same transient user unit,
  manager/kernel validation, 2 GiB RAM, one CPU equivalent, 64 tasks,
  zero swap, 120s service limit, and 3 GiB available host RAM preflight.
  No changes to installed Ollama, Guardian, API or production routes.
- One fixed authored Portuguese query, no source library, no input
  parameter, no real user data. Reuse R3b exact wire contract and validate
  that the internal worker constructs identical bytes. Proposed 768
  dimensions and 2048-token context; no silent truncation, dimension
  override, fallback or retry. Server token count is a claim, not
  independent tokenizer qualification.
- Private Ollama 0.40.25 instance with exact R3c pinned engine and Nomic
  manifest, no GPU devices, no external interfaces, no cloud, no other
  model. Only /api/version, /api/tags and one /api/embed on isolated
  numeric loopback. Strict singleton model inventory and full digest.
  Same read-only root and internal artifact rehash; no shared library
  digest guarantee. Fixed CPU-only request with num_gpu=0 and two threads.
- A private test Guardian explicitly allows four fixture/model/resource
  actions; no production grants or policy changes. Check current epoch
  and permissions before launch, during bounded transport and before
  evidence. This is NOT R3a's full reviewed source/approval coordinator,
  and the private test policy does not grant production authority.
- Reuse the 128 KiB bounded response and send/result frame protocol from
  the reviewed native translation script, accept exact wire digest,
  expected model, finite nonzero exact-dimensional vector and token
  count. No raw vectors leave printed evidence; report only digests,
  dimension/token claim and resource observations. Stop and reap private
  daemon/sandbox, check singleton group, rehash artifacts before evidence,
  collect the service and cgroup before PASS. No persistent vector cache.
- R4a establishes one positive synthetic protocol attempt only.
  Actual inference cancellation on Guardian STOP, ranking quality,
  full class-separated guarded source integration, exact tokenizer
  coverage, physical ext4 integration and production activation remain
  separate unqualified gates. No merge to master.

## Development evidence

Python 3.12.16 partial workspace; eight parent dependency/checkpoint
blob hashes match. Seven focused tests passed covering exact fixed
wire/mounts, isolated inventory, denied arbitrary requests, real private
Guardian permissions and revocation, response rejection and worker
endpoint order/daemon cleanup using mocks. A test initially failed due
to an import before the pre-launch revoked guard; moved the guard before
the import and reran all tests successfully. No native Ollama or bwrap
execution here. Regression: 56 modules, 535 cases, 534 passed, one skipped
(full app checkout unavailable), zero errors/failures, 23.425s. Three
pytest-only scanner modules excluded (pytest unavailable); no dependency
installation attempted.

Next: full Launcher library pytest and
`/usr/bin/python scripts/qualify_library_semantic_native.py --models-dir /var/lib/ollama`.
If any native runtime, envelope, dimension or budget check fails, retain
the failure and investigate without relaxing the gate. R4b then qualifies
actual request cancellation and synthetic semantic ranking separately.
Rollback: discard draft changes, no live state changes.
