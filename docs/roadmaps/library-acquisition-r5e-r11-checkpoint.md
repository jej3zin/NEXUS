# R5e R11 — Native protocol fixture qualification

Project: NEXUS v1.2.4, branch feature/v1.2.4-content-acquisition, draft PR #148.
Parent: 362bad87b10b872d6c4401b84cc80f0949d3f559; base master: 331347293c9147066108b70838e019173376b2c3.
Scope: offline synthetic qualification only; production network/sharing grants remain unchanged.

## Changes

- Keep the existing strict wire profile and relay default. Add an explicit
  native-fixture profile for classic v1, limited to 64 pieces of at most 16 KiB.
  Clear only known capability advertisements (BEP 4/5/6/10), discard valid
  HAVE, BITFIELD and UNCHOKE rather than exposing them to the synthetic peer,
  and enforce exact piece ranges on REQUEST/CANCEL. Reject unknown capability
  bits, extensions, malformed messages and all outbound PIECE messages.
- Reuse the bounded anonymous Unix relay and real Guardian permission/worker
  lease; no production authorization, API, job integration or default grant.
- Add a standalone physical acceptance fixture: an isolated native client
  connects once to a loopback TCP bridge, with the synthetic source reachable
  only through the guarded Unix relay. Verify all pieces, final bytes and audit.
  The script uses explicit v1 metadata, no trackers or web seeds, no user data.
- Replace the earlier /proc/1 namespace lookup with the operator's captured
  outer namespace identifier, and independently require loopback-only interfaces.
  This is a trusted-operator test guard, not a production sandbox attestation.

Protocol references: [BEP 3](https://www.bittorrent.org/beps/bep_0003.html),
[BEP 4](https://www.bittorrent.org/beps/bep_0004.html),
[BEP 6](https://www.bittorrent.org/beps/bep_0006.html),
[BEP 10](https://www.bittorrent.org/beps/bep_0010.html).

## Development evidence

25 Dec 2026 (America/Sao_Paulo). Selected files were materialized from the
candidate and checked against Git blob identities before changes; not a complete
checkout. Python 3.12.16 and 3.13.5: 170 targeted unittest cases passed each
(acquisition, scanner/quarantine and torrent relay). Ten new cases include
fragmentation, malformed capability and control frames, exact piece bounds,
partial/complete simulated upload attempts through the real Guardian gate,
real denial/revocation, lease release, and a full real loopback TCP/Unix bridge
with a simulated engine and exact 64 KiB payload. Ten repeated runs of the new
suite passed; both scripts compiled successfully. The broad unittest discovery
also encountered three pytest-only imports missing pytest in this executor;
those modules were excluded from the targeted 170-case run. Full library
regression remains a CI/operator check.

Native libtorrent is not installed in this executor, and netlink operations
inside its user/network namespace are denied (ip link and interface inventory).
Host invocation of the new script without the namespace identifier was refused.
The native script has not been run with libtorrent; the bridge and controller
were exercised locally with a simulated engine. No native zero-upload claim is
made. No dependency installation, privileged action or real external transfer.

## Physical acceptance on Launcher

From a clean checkout of this revision on the operator's machine:

    export NEXUS_HOST_NETNS="$(readlink /proc/self/ns/net)"
    unshare --user --map-root-user --net bash -c '
        set -Eeuo pipefail
        ip link set lo up
        timeout 75s /usr/bin/python scripts/qualify_library_torrent_relay.py
    '

Expected: R5e R11 NATIVE TRANSFER PASS. Failure is evidence to investigate,
not grounds to weaken the strict profile or silently bypass the relay.
Following positive native acceptance: actual native upload challenge while
partially and completely downloaded, cancellation/teardown, resume and independent
production topology qualification. Never infer those guarantees from the
positive fixture. Master and active installation are untouched; rollback
consists of reverting this experimental commit on the feature branch.

## Operator acceptance (25 Dec 2026, America/Sao_Paulo)

The Launcher operator supplied the terminal output for exact commit
a6b9be908eb5d1ecbfa5c7f0144dd12359eea3b0: R5e R11 NATIVE TRANSFER PASS,
including SHA-256 ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d.
Both GitHub workflows subsequently completed successfully (NEXUS validation
51875287738 and NEXUS Foundation 51875287724). This establishes the positive
native download in the isolated fixture; not a native upload, resume or
production topology qualification. See the R12 checkpoint for paired controls.
