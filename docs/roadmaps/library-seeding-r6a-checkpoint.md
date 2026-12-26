# NEXUS v1.2.5 — R6a route evidence parser correction

Parent 64e33fc2d7ee3e295fd8d17c151075e9b0bf6522; draft PR #149,
feature/v1.2.5-library-seeding. Launcher R6 operator evidence:
777 tests and 654 subtests passed in 25.88s. The actual transient
service passed exact manager identity and kernel caps (memory
768MiB, swap 0, CPU 50%, tasks 64). It then failed closed after
namespace entry at the assertion that /proc/net/route contained
exactly one line. No sender or fixture was launched. Service
reported exit 1, runtime 1.002s and memory peak 21.3M.
Full resource qualification is NOT yet accepted.

The log does not include the actual route table, so the reason for
the extra/missing line is unconfirmed. Counting lines was not a
semantic check: whitespace and harmless local routes must not be
mistaken for external reachability. R6a keeps the independent
namespace identity and exact loopback interface checks, reads
/proc/self/net/route and validates the canonical header and row
shape. Ignores whitespace-only lines; allows empty route table
or strictly gateway-free IPv4 routes wholly contained in 127/8
on lo. Rejects default, non-loopback, gateway, nonlocal and
malformed routes, noncontiguous masks and ambiguous/missing
headers; parses native-endian address encoding. Diagnostics
identify the rejected row/reason without dumping addresses.
No relaxation for public or other private-network destinations.
NoNewPrivs evidence is also parsed by exact unique field value,
not whitespace formatting. Other manager/kernel resource checks,
process contention, STOP, SIGKILL, recovery, budget and isolation
boundaries are unchanged. No physical ext4, IPv6 routing policy,
filesystem sandbox or public-network qualification claimed.

New tests cover local routes and blank lines, malformed/foreign
interfaces, default and external destinations, gateway flags and
gateways, invalid masks (including inverse host masks), and
NoNewPrivs missing/duplicate/non-1 evidence. Existing actual local
child-process fixture remains unchanged. The host route contents
must be independently revalidated by rerunning the exact revision
on Launcher. Neither CI nor development parser fixtures are
substitutes for actual cgroup/netns acceptance. No production
upload, deployment, master merge, or release activation.

Partial-workspace unittest regression: 335 collected in 31 modules.
Python 3.12.16: 334 passed, 1 skipped, 17.118s.
Python 3.13.5: 331 passed, 4 skipped, 16.804s.
Three pytest-only modules excluded; skips are unavailable full app
or FastAPI fixtures. Changed modules compiled. All nine focused
resource methods passed, including actual local process fixture.
Host R6a resource validation and CI pending; R7 remains gated.
