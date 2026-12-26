# NEXUS v1.2.5 — R6b structured network namespace route evidence

Parent d98f9f2b36725e60d063542948cab5b90ca338c9; draft PR #149.
R6a Launcher: 780 tests, 674 subtests passed in 26.51s.
Actual transient service again passed exact manager and kernel
limits (768MiB memory, zero swap, 50% CPU, 64 tasks), then failed
closed on the IPv4 procfs header before creating the fixture.
Service exit 1, runtime 1.177s, memory peak 20.8M. No worker
or upload launched. The actual procfs contents were not logged,
so the header anomaly's cause remains unknown. R6 host acceptance
is pending.

Replace the fragile procfs text parser with bounded structured
iproute2 evidence from the kernel: /usr/bin/ip -j -4 route show
table all, inside the already verified separate network namespace.
Use absolute executable path, minimal environment, five-second
timeout and require successful command, valid nonduplicated JSON
list with bounded size and count. Check namespace/interface
identity both before and after query. No fallback to host routes,
no network connections, no changes to interface configuration.
Empty list is valid; otherwise only routes wholly within 127/8,
on lo, with expected kernel provenance and local/main table.
Fail closed on default routes, nonloopback destinations/devices,
gateway, multipath/nexthop, encapsulation, noncanonical prefixes,
unexpected flags/types, unknown fields, and malformed data.
NoNewPrivileges verified before the query. Existing manager,
cgroup caps, slot contention, STOP/SIGKILL, recovery and ledger
checks are unchanged. No production grants or real upload.

Tests exercise empty and known kernel-loopback JSON, external
route and malformed/unexpected/duplicate field refusals, exact
command and environment, pre/post namespace checks, query failure,
timeout and missing executable. Existing real local process
fixture remains. Actual netlink invocation attempted in the
development environment returned Operation not permitted; no
host cgroup available. Real rootless namespace and kernel
resource acceptance must occur at Launcher, not inferred from
parser tests. Physical ext4 stays deferred; no remount. No
merge or production deployment.

Development regression: 336 collected in 31 unittest modules;
Python 3.12.16: 335 passed, 1 skipped (17.884s);
Python 3.13.5: 332 passed, 4 skipped (16.322s).
Three pytest-only files excluded; skips concern full app/FastAPI
dependencies. All ten resource unittest methods passed; compiled
changed Python files. R6b CI and full Launcher acceptance pending.
