# NEXUS v1.2.5 — R6 process, Guardian and resource qualification

Parent 721e6250590279c7c121166765e9a571a7736426; draft PR #149,
feature/v1.2.5-library-seeding. R5 Launcher 771 tests and 637
subtests passed in 22.61s; both CI workflows succeeded.

## Acceptance fixture

New standalone qualification script, no production launch path or
changes to R1–R5 adapter, policy, ledger or acquisition relay.
All data generated in-module, sockets anonymous Unix stream pairs
with same-process peer credentials. New private temporary DB,
three exact proposed fixture plans and independent shared-control
Guardian provisioned only within that scratch directory. No user
file, catalog volume, quarantine, public peer, tracker or interface.

The supervisor checks an unapproved peer gets zero bytes. For two
separate plans, a child process owns the actual sender; its reader
thread independently verifies the first complete fixture piece and
wire header before declaring readiness. Supervisor checks durable
reserved/confirmed counters before proceeding. While that process
holds its worker lease, a second plan's actual socket attempt and
passive recovery are both rejected. No contender bytes or ledger
charge. The first worker is revoked via genuine cross-process shared
Guardian STOP; the reader observes no additional frames. No
automatic restart. Supervisor explicitly resumes Guardian only
inside this synthetic fixture. Second worker is killed by genuine
SIGKILL and reaped. Both paths check exclusive lease freedom, reopen
a new SQLite connection, recover exact abandoned attempt without
refund and use a fresh upload authorization for exact synthetic
stream replay. Verify all receiver bytes and SHA-256, cumulative
charge of one prior 16 KiB piece plus the complete 32,788-byte retry,
remaining 0, further upload refused before response. No plan state
promotion. Audit confirms four actual upload approvals, recovery
and stop/resume. The separately written synthetic original remains
byte-identical with same inode, size and mtime.

As established by R5, replay starts from the beginning; no claim of
receiver-persistent missing-piece resume. No real-file shares.

## Host resource gate

Default script invocation creates dedicated transient user unit
nexus-seeding-resource-qualification.service (never replace or
stop another unit). Reuse previously qualified acquisition
resource constants/checkers, not its upload path. Before starting
fixture: exact user app.slice cgroup v2 path, manager invocation
identity/MainPID/active state and expected properties; kernel
memory.max=768MiB, memory.swap.max=0, cpu.max=50000/100000,
cpu.max.burst=0, pids.max=64. RuntimeMaxSec=120,
TimeoutStopSec=5, KillMode=control-group, NoNewPrivileges, no
delegation. Read cgroup controls; never write cgroupfs or require
sudo. Enter rootless separate network namespace with only loopback
and no IPv4 routes. No network peer or filesystem sandbox claim.
The supervisor and child must be the only two live group processes
during contention and only supervisor after each teardown; reject
nested cgroup. Verify before/after group memory peak, swap, tasks
peak, CPU usage/throttling, no ceiling/OOM/pid-limit events.
No stress-to-OOM or deliberate limit exhaustion. Verify unit and
cgroup collected before printing the host resource PASS marker.

--fixture-only exercises actual local processes, sockets, shared
Guardian, ledger and recovery without asserting host limits or
namespace isolation. Failure of host enforcement is not silently
replaced by the local fixture. Physical ext4 remains deferred:
no remount, migration or writes to user's recovery volume.

## Development verification

Six new unittest methods: exact manager and cgroup identity and
property rejection, live member/nested group checks, existing-unit
refusal, manager mismatch before namespace entry, private storage
refusal, and true two-child-process qualification via subprocess.
Local fixture passed: independent STOP, SIGKILL, contention,
lease recovery, valid retry, budget exhaustion and original
preservation. This development environment has no /sys/fs/cgroup;
physical systemd limits and rootless netns not exercised here.

Partial-workspace unittest regression: 332 collected in 31 modules.
Python 3.12.16: 331 passed, 1 skipped in 17.046s.
Python 3.13.5: 328 passed, 4 skipped in 16.477s.
Three pytest-only modules excluded; unavailable full application or
FastAPI dependencies account for skips. Changed modules compiled.
Launcher full library pytest plus default script invocation required
for R6 acceptance. R6 CI pending. No master merge, release, physical
ext4 or production upload qualification.
