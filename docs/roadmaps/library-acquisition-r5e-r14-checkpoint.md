# R5e R14 — Isolated native worker and outer independently guarded relay

NEXUS v1.2.4; draft PR #148; branch feature/v1.2.4-content-acquisition.
Parent: 91b297322987eea08b0f541cb40cf4b4b4f58ba9.
Base master: 331347293c9147066108b70838e019173376b2c3.
25 Dec 2026 (America/Sao_Paulo).

## Confirmed prior checkpoint

R13 physical native resume PASS per Launcher receipt. Both CI workflows
passed. Exactly 32768 bytes preserved and 32768 missing bytes transferred;
final SHA-256 matched. Crash recovery and production containment were not
qualified.

## R14 topology and acceptance

A separate rootless bubblewrap process has a distinct user/network/PID/mount/
IPC/UTS namespace, no added capabilities, further user namespaces disabled,
minimal read-only system and two fixture-code mounts, and one writable
synthetic destination. The only inherited bidirectional data endpoint is
stdin, an anonymous Unix socket leading to the outer real Guardian-gated
download-only wire relay. The native client connects to one loopback TCP
bridge within the worker's own network namespace. No outer network listener
can be reached through that bridge. Worker stdout/stderr are reporting
pipes, not host network sockets.

Before starting libtorrent, trusted worker probes check distinct network
namespace, loopback-only interfaces, NoNewPrivileges, zero permitted/effective/
ambient capabilities, inherited descriptor inventory, hidden outer private path
and environment, raw socket refusal, and disabled nested user namespaces.
The outer controller operates live IPv4 TCP, UDP, filesystem and abstract
Unix decoys. IPv6 TCP is also checked when the outer loopback supports it;
its absence is explicitly reported. Each decoy must pass a positive control
before the worker runs. The inner worker attempts the same endpoints; the
outer controller independently checks that no traffic arrived. UDP send
success locally does not count as leakage or proof of containment; the
outer receiver is the arbiter.

The only positive data route is the anonymous Unix relay, serving all four
fixed synthetic 16 KiB pieces. The outside controller verifies exact payload,
the worker report, audit, lease release and completed transport threads.
Strict sandbox launch failure is failure of the qualification, not permission
to retry unisolated. Existing R11/R12/R13 fixture bridge/settings were extracted
into a stdlib-only shared module without changing their behavior; no new runtime
grant, public transport or production API was introduced.

Linux network namespaces isolate IP networking and abstract Unix namespaces;
filesystem Unix paths require separate mount isolation. See Linux
[network_namespaces(7)](https://man7.org/linux/man-pages/man7/network_namespaces.7.html)
and [bubblewrap options](https://github.com/containers/bubblewrap/blob/main/bwrap.xml).
This tests a synthetic inner/outer layout, not an exhaustive hostile-code
sandbox attestation. The host /usr is a read-only system mount, not a curated
production root; stdout/stderr are trusted-fixture reporting pipes and are
not a validated production log boundary. No public-peer broker, production
job binding, resource cgroup supervision, untrusted worker compromise or
crash recovery has been qualified. Do not enable external acquisition.

## Development evidence

Python 3.12.16 and 3.13.5: 184 targeted unittest cases passed each, including
47 torrent relay cases. Four new cases verify strict command and minimal
mount construction, exact report handling, live TCP/UDP decoy detection, and
a real separate process inheriting an anonymous Unix socket, transferring the
exact fixture through the real outer Guardian relay with a simulated engine.
Ten repeat runs of the new suite passed; scripts compiled. Host invocation
without the operator-created namespace was refused. Three pytest-only modules
were excluded as before. Named AF_UNIX socket creation is denied by the cloud
executor; physical Unix decoys not run here. Actual bubblewrap launch is also
blocked by this executor at the loopback NETLINK_ROUTE operation. Native
libtorrent is absent locally. The actual isolated native worker and full
decoy checks require the Launcher operator test.

## Operator acceptance

From a clean checkout of this commit on Launcher, use an outer isolated
namespace as defense in depth; bubblewrap creates a second, independent inner
network namespace. No sudo, package installation, external connections or host
firewall changes:

    export NEXUS_HOST_NETNS="$(readlink /proc/self/ns/net)"
    unshare --user --map-root-user --net bash -c '
        set -Eeuo pipefail
        ip link set lo up
        timeout 90s /usr/bin/python scripts/qualify_library_torrent_isolation.py
    '

Expected marker: R5e R14 NATIVE ISOLATION PASS, final SHA-256
ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d.
After acceptance, separate production broker/Guardian job binding and exact
R6 quarantine handoff are the next tasks. Master, active installation and
production permissions remain untouched; rollback by reverting this feature
branch commit.

## Operator receipt

Launcher returned R5e R14 NATIVE ISOLATION PASS at exact candidate
63221ec7345573d67bc85d748ec0393c942cdcf3. Outer TCP, UDP and Unix positive
controls passed; inner namespace, capabilities, inherited descriptors, outer
TCP/UDP/filesystem and abstract Unix decoys, IPv6 TCP, private path/environment,
raw socket and nested user namespace checks passed. Actual native transfer
through the outer Guardian and independent relay matched SHA-256
ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d.
CI: NEXUS validation 51879490778 and NEXUS Foundation 51879490792 succeeded.
This does not qualify a public broker or production job binding.
