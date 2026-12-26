# R7a — Native controller crash and descendant cleanup qualification

NEXUS v1.2.4, draft PR #148, feature/v1.2.4-content-acquisition.
Parent 1969205bfb8a3bc1265dc349f69a045cdedc8647;
master base 331347293c9147066108b70838e019173376b2c3.
25 Dec 2026, America/Sao_Paulo. R6d full Launcher test receipt recorded.

## Candidate

- Qualification script only, no new production transport, service, API,
  default permission, database migration or policy grant. A fresh dedicated
  supervisor with no children enables Linux child subreaper and checks the
  readback. It forks its own controller with parent-death linkage and
  independent connections. The same isolated bwrap/libtorrent launch,
  anonymous Unix socket, Guardian relay and live outer decoys are used.
  A trusted launcher hook exposes only its own Popen to the test controller.
- The owner thread publishes exactly the first 32768 verified fixture bytes.
  The source ledger confirms those two pieces and a missing-piece request
  remains outstanding; outer decoys remain quiet. The active native process
  is captured using a pidfd and checked alive before the supervisor sends
  SIGKILL to the exact controller (pidfd), not to the engine.
- Require actual controller death by SIGKILL, exact native pidfd exit and
  wait4 ECHILD (all adopted descendants gone or reaped) within five seconds,
  without issuing a cleanup kill on success. A surviving descendant,
  unavailable evidence, premature exit or missing barrier fails; cleanup is
  separate and limited to known pidfds and the dedicated supervisor's own
  unreaped direct children. On failure retain the private synthetic evidence
  directory; no auto-recovery or production path changes. In procfs without
  the optional children file, no absence is inferred: wait4 and pidfds
  remain mandatory.
- Reopen both SQLite databases, verify quick_check and exact saved SHA-256
  prefix, active revision and absence of quarantine receipt. Check both
  directory leases. Explicit authorized recover/requeue and fresh native
  disk recheck; only two missing pieces accepted, exact whole SHA-256, one
  pending quarantine item, original retained, Guardian audit and freed
  leases. Verify no unexpected adopted descendants after normal resume.
- Measure observed phase wall times, total supervisor/reaped-child CPU
  seconds, supervisor maximum RSS, largest reaped child maximum RSS.
  These are fixture observations; maximum RSS is not simultaneous group
  memory, cgroup limit enforcement, production throughput, or capacity
  qualification. The fixture contains only 64 KiB of generated content.
  There is no public connection, upload authorization, or release.

## Development evidence

238 targeted library unittest cases in Python 3.12.16 and 3.13.5 each
(23 modules; three additional cases). Six repeat runs of three focused
cases passed before the final pidfd preflight/readback hardening; focused
and full regression re-run after the hardening. Changed modules compiled.
Three pytest-only modules excluded as in R6d. Actual Linux process
subreaping, SIGKILL, pidfds, SQLite reopening, leases, and Unix socket
transfer exercised in a dedicated executable supervisor, with a fake
separate protocol engine using parent-death linkage, substituted decoys
and volume discovery. Negative control intentionally leaves a subprocess
alive: require timeout/failure, cleanup and no success marker. Premature
controller exit similarly must fail. The cloud's procfs omits the optional
children file; adjusted to use waitid/wait4 for evidence and exact pidfds
for known-process cleanup; tests then passed. No actual native engine or
bwrap in this development test. Full Launcher pytest and actual native
qualification remain pending.

## Launcher acceptance

Run all library tests at the exact candidate revision with the existing
Python 3.12 environment, then in an operator-created fresh loopback-only
network namespace run:

    export NEXUS_HOST_NETNS="$(readlink /proc/self/ns/net)"
    unshare --user --map-root-user --net bash -c '
        set -Eeuo pipefail
        ip link set lo up
        timeout 150s /usr/bin/python scripts/qualify_library_torrent_crash.py "$@"
    ' bash --fixture-filesystem

Use --data-dir /mnt/nexus-r8-ext4 instead only if this is still an approved,
existing writable separate ext4 directory. No sudo. Only a newly created
private synthetic fixture directory is used; on failure its path is printed
and retained for review. Markers R7a NATIVE CRASH FIXTURE PASS or
R7a NATIVE CRASH PHYSICAL EXT4 PASS. Expected native child exit, 32768 bytes
confirmed, 32768 missing bytes transferred after recovery, SHA-256
ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d, observed
wall/CPU/RSS. No marker if the process survives or evidence is incomplete.

## Remaining limitations

Physical ext4 still pending until explicit physical pass. PID-subtree cleanup
in this fixed synthetic topology is not cgroup enforcement or attestation
against noncooperating production code. No power-loss guarantee or repair
of unmatched tails. Public broker, policy, resource budgets and R7
integrated scanner/release-boundary audit remain separate work. R8
independent acceptance and explicit owner approval precede integration.
No merge or deployment performed.

## Operator receipt — partial, not accepted

Launcher at exact c60944638c56f087fb759638ffa4508491e1c1ea:
683 passed, 345 subtests passed, no tests failed, 14.36 seconds.
Actual isolated libtorrent/bwrap controller SIGKILL, captured native pidfd
exit and no remaining children: PASS in 0.021 seconds. Both databases
reopened, 32768 bytes verified, no receipt at the crash boundary, leases
free. The script reached the last check after the fresh-resume handoff
checks, but failed at require(not reap_all(5), ...). reap_all returns its
reaped-status map only after wait4 ECHILD; hence this specific failure
means the map was nonempty, not that the deadline was exceeded. The exact
terminal status codes were not printed in R7a. Retained synthetic evidence:
operator's private /tmp/nexus-r7a-ih1gyk5k directory. Do not delete it
automatically. No final PASS, no resource summary. Fixture-filesystem
mode selected; physical ext4 still unqualified. Both CI workflows completed
successfully: validation 51885699735 and Foundation 51885699544.
R7b corrects the liveness/terminal-status distinction and gates complete
output publication before handoff. A fresh real native qualification is
required; this receipt is not retroactively marked successful.
