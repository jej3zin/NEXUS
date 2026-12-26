# NEXUS v1.2.4 — R7d native resource and live queue contention qualification

Parent adfdf3ad5e2056d971558168557c00eeea5c19c8, branch
feature/v1.2.4-content-acquisition, draft PR #148. No merge/deploy.

## Qualification profile (not production settings)

A single named user systemd transient service under app.slice bounds the
native crash/resume fixture, its controller, relay, helpers, and bubblewrap
engine. No global configuration or installed unit; --collect is used.
MemoryMax 768 MiB, MemorySwapMax 0, CPUQuota 50% of one logical CPU with
100 ms period and zero CPU burst, TasksMax 64 (threads included),
RuntimeMaxSec 120, TimeoutStopSec 5, KillMode control-group,
NoNewPrivileges yes, Delegate no. These are deliberately conservative
fixture caps proposed for the owner's hardware, not a throughput claim
or measured production optimum. ClamAV remains on its separately
qualified scanner profile (2 GiB/50%/32 tasks/120 s). No combined
acquisition+scanner production resource profile is asserted.

The host-side service checks its own InvocationID, MainPID, exact user
cgroup path and manager resource/teardown properties before executing
unshare --user --map-root-user --net. The existing outer loopback-only
namespace and inner bwrap isolation are retained. Inside the namespace,
read-only kernel cgroup v2 checks require exact cpu.max/burst,
memory.max/swap.max and pids.max, group memory.peak and pids.peak,
CPU counters, no resource ceiling or OOM events, and live membership of
supervisor, controller and captured native-launch PID during the active
checkpoint. A fresh second queued job is challenged using an independent
DB connection and directory description while the first is active;
WorkerBusy before START, no worker launch, history, partial or receipt.
Existing native SIGKILL and disk recheck/resume acceptance retained.
The second job remains queued throughout.

After teardown the same cgroup must contain only the supervisor and no
nested groups. Whole group memory peak (includes charged cache and service
startup), peak task count, fixture CPU-use delta and throttle counters are
reported. After successful service exit require unit and cgroup collection
before final PASS. Fixed unit name prevents simultaneous cooperating R7d
qualification services; normal production admission remains per trusted
queue/directory, not host-wide. No other unit is stopped or replaced.
Natural workout is not an OOM/fork-bomb challenge; configured bounds and
normal usage are measured, not force-tested, ancestor caps may be stricter.
Requires supported systemd user service and cgroup v2 counters, including
memory.peak, pids.peak and cpu.max.burst; missing or mismatched evidence
fails closed. No public peers, external transfer, swap stress, or new
default permissions.

Corrected R7c optional physical volume mode to use the partial directory
relative to the inspected mountpoint, not relative to the harness root.
Synthetic nested-volume smoke verified this path; no actual ext4 yet.

## Development verification

Eight new regression tests (7 fake cgroup/manager parsing and admission
checks, 1 actual synthetic protocol child with live queue contention during
the checkpoint). Targeted library unittest regression: **259 passed**
on Python 3.12.16 and 3.13.5 (25 modules per interpreter; 3 pytest-only
modules excluded as in R7c). Focused resource suite rerun after final path
helper cleanup. Changed Python compiled. Existing synthetic real process
crash/leases/DB exercised. Kernel resource files are substituted in parser
tests. Cloud cannot independently launch Launcher user systemd, libtorrent
or real bwrap scenario; actual group resource and physical result pending.

## Launcher acceptance

Fetch exact R7d head, run full library pytest, then from ordinary host
account (no sudo, no wrapping unshare):
  /usr/bin/python scripts/qualify_library_acquisition_resources.py --fixture-filesystem

Option --data-dir only for an explicitly chosen writable non-root inspected
ext4 mount, e.g. operator's separate test mount if still available. No
automatic disk setup. Expect native checkpoint contention denied before
START, controller SIGKILL and no residual descendants, exact 32768-byte
prefix and missing-only transfer, one pending quarantine object, original
preserved, actual cgroup measurements and no ceiling events. Final
R7d RESOURCE QUALIFICATION PASS only after service and cgroup collection.
On failure preserve synthetic evidence when available; never clear or
manually replace a running unit. Physical ext4 is not proven by the
fixture-filesystem option.

Remaining: physical volume acceptance, public network broker/production
policy and resource budget (not granted or enabled), final independent
acceptance and explicit owner authorization before merge.

## Launcher receipt — 2026-12-26

Exact SHA a3ba94c9638a2f16aae61e51a921b8033a01fd17. Full library
pytest: 704 passed, 368 subtests passed, 15.61s. Operator reported final
R7d RESOURCE QUALIFICATION PASS. Actual user systemd identity, CPU/memory/
swap/tasks caps, shared cgroup at live native barrier, competing job
denied before START, controller SIGKILL (0.020s), no live descendants,
32768 retained bytes and missing-only 32768-byte transfer, final native
fixture digest ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d.
One pending quarantine item; resource counters: group peak 40140800 bytes
(~38.3 MiB), 13 peak tasks, swap 0, fixture CPU 287463 us, 2 throttled
periods / 91566 us, fixture wall 2.053s, service wall 2.847s, service CPU
720ms. No ceiling/OOM events; unit/cgroup collected. User selected
fixture-filesystem; physical ext4 not qualified. The manager warned that
CPUAccounting=yes was ignored as deprecated, but kernel CPU quota and
actual cpu.stat were checked. R7e removes the redundant property without
changing quota or measurement. GitHub validation 51889238470 success;
Foundation 51889238475 in progress at time of checkpoint.
