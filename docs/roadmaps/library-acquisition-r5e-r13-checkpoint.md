# R5e R13 — Guarded native interruption and disk-verified resume

NEXUS v1.2.4; draft PR #148; branch feature/v1.2.4-content-acquisition.
Parent: 7e360537da39862a6c185ed44e224ddbe6505871.
Base master: 331347293c9147066108b70838e019173376b2c3.
25 Dec 2026 (America/Sao_Paulo).

## Confirmed prior checkpoint

R12 physical native upload challenge PASS per Launcher operator receipt;
both positive controls delivered 16384 bytes, both mediated attempts zero.
Both CI workflows succeeded. Scope remains isolated synthetic data.

## R13 acceptance criteria

The new standalone fixture uses the same single-connection TCP/Unix transport,
the real Guardian gate and an independent synthetic source. In phase one the
source advertises all four 16 KiB pieces, serves pieces 0 and 1, but withholds
the other requests. It must observe an outstanding request for a missing piece
and the native engine must report both initial pieces verified before the
controller stops Guardian. Native transport must remain active until the stop.
The source must observe EOF and the relay must return InterruptedError before
the engine is paused/disconnected. The epoch must advance and the stopped
Guardian must deny a fresh relay before explicit resume.

A separate native session is then created without any fast-resume data, with
all downloaded bytes rechecked against the fixture v1 SHA-1 piece hashes.
Before any new connection it must identify exactly those two persisted pieces.
The source advertises all four again but fails the test if a request would
redownload a previously verified piece or repeat any delivered byte range.
Exactly 32768 missing bytes must be delivered, with fresh Guardian admission,
complete final bytes, released worker leases and terminated transport threads.

This is intentionally a graceful, rechecked resume, not a claim of crash-safe
fast-resume data, partial-block persistence, or power-loss recovery.
Libtorrent's documented default file recheck without resume data is used:
https://libtorrent.org/tutorial.html (Resuming a download). The Guardian stop
is cooperative; no claim is made about recalling bytes already in kernel
buffers. The prior strict policy and upload mediation remain unchanged.

## Development evidence

Python 3.12.16 and 3.13.5: 180 targeted unittest cases passed each, including
43 torrent relay cases. Five new cases exercise exact piece coverage, duplicate
and gap refusal, disk corruption/short-piece rejection, a real Guardian stop,
new admission denial, explicit resume and missing-only transfer over real
TCP/Unix sockets with a simulated engine, and redownload refusal. Fifteen
repeat runs of the new suite passed; the new script compiled. Invocation
outside the operator-identified namespace was refused. Three pytest-only modules
were excluded as in R11/R12; pytest and native libtorrent are absent in this
executor. Native physical acceptance still pending; no runtime grant or
production acquisition implementation was changed.

## Launcher acceptance

From the exact clean candidate commit:

    export NEXUS_HOST_NETNS="$(readlink /proc/self/ns/net)"
    unshare --user --map-root-user --net bash -c '
        set -Eeuo pipefail
        ip link set lo up
        timeout 150s /usr/bin/python scripts/qualify_library_torrent_resume.py
    '

Expected: R5e R13 NATIVE RESUME PASS, 32768 preserved bytes, denied stopped
admission, 32768 missing bytes, final SHA-256
ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d.
A failed check is not permission to bypass the relay.
Next: qualify a topology that denies alternate routes independently of the
native engine before any production runtime binding, then R6 exact quarantine
handoff. Master and active installation remain untouched. Rollback: revert
this feature-branch commit.

## Operator acceptance

Launcher operator terminal receipt for 91b297322987eea08b0f541cb40cf4b4b4f58ba9:
R5e R13 NATIVE RESUME PASS. Guardian stopped active relay and preserved
32768 verified bytes; stopped Guardian denied a new relay; fresh session
rechecked disk and received only 32768 missing bytes. Both relay leases
released and all transport workers terminated. Final SHA-256:
ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d.
Both CI workflows succeeded (NEXUS validation 51878070029,
NEXUS Foundation 51878070056). Graceful rechecked resume only; crash recovery
and production isolation remain unqualified. R14 is the next checkpoint.
