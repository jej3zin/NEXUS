# NEXUS V1.2.8 R3d — Native isolation preflight, no embedding execution

2026-12-26. PR #152, draft, branch `feature/v1.2.8-library-semantic`.
Base `2268e8b91a0df29f9a06680280243dcbc246fdf1`.
Parent `360a1494d34d16f71b486a3cc42818ead79a4920`.

Launcher R3c PASS: 965 tests, 1178 subtests, 31.94s. Exact Nomic
manifest and four blobs verified, engine SHA-256 also matched (43243312
bytes). No inference. No runtime or production qualification.

## Scope

Reuse the earlier native translation sandbox architecture and acquisition
resource-counter helpers. New standalone `qualify_library_semantic_isolation.py`
is not a production route, native embedding runner or permission grant.
It never launches Ollama, loads a model, contacts any server or reads
private library sources. Only fixed Python verification/sleep probes.

- Dedicated transient user systemd unit, existing-unit refusal, exact
  manager invocation/main PID/cgroup/policy binding, cgroup v2 caps:
  2 GiB RAM, swap 0, one CPU equivalent (100%), 64 tasks, 120s service
  runtime and 5s stop timeout; minimum 3 GiB available host memory.
  Proposed preflight limits only; engine inference sizing is not established.
- Pin all verified R3c FDs before launching rootless bwrap; private network,
  PID, mount and other namespaces, clear environment, no capabilities or
  nested user namespaces, no GPU devices, no host home/user runtime/model
  directory; only fixed verified files and read-only system binaries and
  libraries. The sandbox rehashes those mounted files, verifies read-only
  mounts and exact V2 layout, confirms loopback-only interfaces, no inherited
  nonstandard FDs and an inaccessible synthetic host decoy. Shared libraries
  are not individually hash-pinned; no adversarial isolation guarantee.
- One normal Python probe exits after an exact bounded readiness frame.
  A second deliberately holds after verification; supervisor observes it
  live in the capped cgroup, then invokes STOP on a private test Guardian.
  Kill and reap the sandbox, verify no other group processes, deny a new
  probe while stopped, and demonstrate old epoch remains revoked after
  resume. This is a **same-controller synthetic STOP** test, not cancellation
  of a native Ollama HTTP request or shared production Guardian.
- Final rehash, host decoy integrity, positive resource deltas, no ceiling
  or OOM events, exact service and cgroup collection before PASS. No stress
  test or actual model admission; unit collection remains a host gate.
  Failed probes or uncertain cleanup do not count as PASS. No master merge,
  real inference, production configuration changes, or new dependencies.

## Development evidence

Python 3.12.16 partial checkout; eight dependency/checkpoint Git blob hashes
match exact R3c parent. Five focused unittest cases pass: exact private
command and six FD mounts, no engine invocation, reject changed identities,
manager binding and caps, readiness frame/deadline/revocation, kernel
limits and ceiling-counter rejection. Regression: 55 modules, 525 cases,
524 passed, one skipped (full app checkout unavailable), zero errors or
failures, 21.792s. Three pytest-only scanner modules omitted because pytest
unavailable; no install. Real systemd, bwrap, physical model mounts and
resource/STOP qualification not executed in development environment.

Next: Launcher full library pytest and
`/usr/bin/python scripts/qualify_library_semantic_isolation.py --models-dir /var/lib/ollama`.
After exact preflight passes, R4 native synthetic embedding protocol,
dimension/token handling, Guardian cancellation of actual inference and
quality/ranking (including representative Portuguese examples) remain
separate gates. No automatic fallback to unverified Qwen, real knowledge
processing or production activation. Rollback: discard isolated draft.
