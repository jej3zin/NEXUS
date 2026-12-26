# NEXUS v1.2.4 — R7f final default-deny boundary regression

Parent 3b0ad1f295bad9859ef7186db8c961964776f043. Draft PR #148,
feature/v1.2.4-content-acquisition, base 331347293c9147066108b70838e019173376b2c3.

## Independent Launcher evidence — R7e

Operator log (26 Dec 2026), exact parent SHA: 708 library pytest cases
and 368 subtests passed (16.54 s). Actual native group limits checked
(memory 768 MiB, swap 0, CPU 50%, tasks 64), active contender refused
before START, controller SIGKILL and native pidfd exit (0.020 s), zero
remaining descendants, exact 32768-byte durable prefix, resumed only
32768 missing bytes. One 65536-byte pending quarantine object; digest
ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d.
Observed synthetic job group peak 41205760 bytes (~39.3 MiB),
13 tasks, zero swap, 303328 us CPU, 2 throttled periods / 114219 us,
2.078 s wall; service 2.988 s runtime, 793 ms CPU.
Actual service/cgroup collected before scanner starts. Actual ClamAV
1.5.5 verified exact recovered receipt, pinned signatures
cvd:main63:daily28221:bytecode339:sha256:5582e05cc1e8cd4380ffbb2425f6c3fe441def22297f39956a1aa249b3fefe82.
Original and stored bytes preserved, review audited, release blocked,
contender unchanged, scanner idle. R7e NATIVE SCAN FIXTURE PASS.
Volume discovery substituted at operator choice: dedicated physical
ext4 qualification remains outstanding. Measurements are for the small
synthetic fixture, not production throughput or capacity estimates.

## Boundary review and changes

Tests only; no production permissions, API, adapter, installation,
service, or policy changes. PR review at the parent found 67 changed
paths, all library modules/tests, qualification scripts or roadmap
documentation. Foundation's managed and legacy Guardian startup uses
the same literal action policy; even its widest approval set excludes
library actions. Offline/private remove external network approval.
The added regression derives the allowlist and broadest approval set
from actual Foundation source; it discovers literal library action
declarations and checks real Guardian denial/denied approval using
isolated databases. An unrelated network grant cannot authorize these
actions. Static checks prevent experimental acquisition/torrent imports
from non-library runtime modules and HTTP framework imports in library
modules. The complete-backend route-table test requires import of actual
app without lifespan, no production DB opened; no acquisition/torrent/
quarantine route or experimental endpoint. Existing native per-action
denial tests additionally verify zero revision change, checkpoint,
quarantine object, partial file or worker launch. An approval-required
rather than explicitly permitted action likewise blocks launch even if
a token exists; native qualification never accepts approval tokens.

These are targeted regression checks, not a proof against arbitrary
dynamic dispatch, malicious same-UID code, compromised kernel or future
unreviewed modifications. HTTP remains loopback qualification only;
native torrent remains isolated synthetic v1 single-file/one-block
piece profile with 512 KiB cap. Public transport, broker, authorization,
production scheduling, persistent seeding, positive CLEAN coverage
and automatic release are not qualified or enabled.

## Development verification

Targeted regression: 268 tests executed, 267 passed and 1 skipped
on each of Python 3.12.16 and 3.13.5 (26 modules; three pytest-only
modules still excluded from this local unittest run).
The route-table test was skipped because the development workspace
contains only a partial backend checkout. Static import checking here
also covers only available source; full checkout CI/Launcher must
exercise it. Both changed test files compiled. No new native run,
since production/qualification execution code is unchanged. Parent
native result is not represented as a run of this new SHA.

## R8 gate

Fetch exact R7f SHA, run full library pytest using Launcher Python 3.12
and require route-table test to run (not skip), plus successful CI.
Physical ext4 remains a separate acceptance gate. If owner elects to
qualify it, run the prior R7e command with --data-dir pointing to an
explicitly approved, writable, non-root ext4 mount; never fall back to
another volume. Otherwise record the physical condition still unmet,
not a physical PASS. No release to real networking, production
deployment, automatic merge or automatic release. Independent acceptance
and owner integration authorization remain required.

## R7f1 correction — router inventory compatibility (26 Dec 2026)

Operator ran full Launcher library suite on
dfd88301107252202da81c51232309f674ac451f: 712 passed, 442 subtests,
one failed in 18.94 s. Failure: actual FastAPI route table includes
_IncludedRouter lacking .path. Not a demonstrated acquisition runtime
failure; the route exclusion gate had not yet been completed.

Test-only correction traverses included routers recursively, accumulates
effective prefixes (including repeated inclusion of the same router),
audits HTTP and WebSocket leaves even when excluded from OpenAPI,
checks low-priority route entries when present, and rejects unsupported
or cyclic topology instead of skipping it. Opaque ASGI mounts/hosts are
not considered audited; their introduction requires explicit review.
Flat route tables also remain supported. No lifespan startup or endpoint
execution. No production route, dependency, permissions or behavior
changed. Three synthetic tests on actual FastAPI 0.141.1 verify nested
and repeated includes, hidden route and WebSocket inventory, forbidden
prefixes, disguised module endpoint and opaque mount refusal.

Development: Python 3.12.16 targeted unittest regression 271 cases,
270 passed, one skipped (actual Foundation route table requires full
checkout). Python 3.13.5 has no FastAPI in the partial development
checkout: 267 passed, four skipped (actual app and three FastAPI fixture
tests). Full checkout must run all new route tests; missing FastAPI
is not accepted as a skip there. Focused final boundary suite: six
passed, one skipped on Python 3.12; py_compile passed.
Neither the full application route table nor a new native/physical
qualification was tested in this workspace. Fetch the correction SHA
and rerun full Launcher pytest and CI before R8.
