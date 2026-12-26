# R5e R12 — Paired native upload challenge

NEXUS v1.2.4, draft PR #148, branch feature/v1.2.4-content-acquisition.
Parent: a6b9be908eb5d1ecbfa5c7f0144dd12359eea3b0.
Base master: 331347293c9147066108b70838e019173376b2c3.
25 Dec 2026 (America/Sao_Paulo).

## Confirmed prior checkpoint

R11 native mediated transfer PASS on Launcher per operator terminal receipt,
exact SHA above. Both CI workflows passed. No real-world redistribution,
native upload prevention, mediated resume or production containment certified.

## Changes and acceptance criteria

The experimental fixture native policy now raises a distinct WireUploadRejected
for a structurally valid PIECE in the exact fixture range; malformed PIECE still
fails closed without counting as a qualified upload attempt. The strict default
policy and relay authorization are unchanged.

A new operator script starts four isolated sessions with verified synthetic
files (first piece only; all four pieces). No seed mode or skipped verification.
Each availability state has a positive control (unfiltered, exclusively to the
anonymous Unix synthetic requester) and a separate mediated challenge.
The synthetic peer claims no pieces and provides no content. It waits for
a locally observed native UNCHOKE and sends one exact request. The independent
passive observer validates the raw native PIECE against the known content;
the requester independently checks delivered bytes. No claim is accepted if
the engine never tries to upload. With mediation the expected outcome is the
typed rejection, requester EOF without a partial or complete payload, audit,
released worker lease and termination of all transport workers. Positive control
must deliver exactly 16384 bytes. A normal post-rejection bridge half-close
can yield EPIPE/ECONNRESET/ENOTCONN; these are accepted *only* after the exact
raw payload, typed rejection and zero delivered bytes have been established.

No production topology, runtime grant, API or native sharing permission is
introduced. No real data, tracker, DHT, public peer or network transfer is
used. The synthetic positive control intentionally lacks the wire filter;
it is not an available production fallback.

## Local development evidence

Python 3.12.16 and 3.13.5: 175 targeted unittest cases passed each, including
38 torrent relay cases and the five new R12 cases. Real TCP loopback, anonymous
Unix sockets, real Guardian and real wire relay; engine simulated. The newly
added tests check typed/malformed rejection, fragmented observation, all four
paired cases and failure when a native upload attempt is absent. Fifteen repeat
runs of the new suite passed; scripts compiled. The same three pytest-only
modules were excluded as in R11 because pytest is absent locally.
No native libtorrent is installed in this executor. Physical test not yet run
and must not be marked PASS until operator evidence for this revision arrives.

## Operator acceptance

Run this script only in a freshly created loopback-only network namespace:

    export NEXUS_HOST_NETNS="$(readlink /proc/self/ns/net)"
    unshare --user --map-root-user --net bash -c '
        set -Eeuo pipefail
        ip link set lo up
        timeout 270s /usr/bin/python scripts/qualify_library_torrent_upload.py
    '

Expected final marker: R5e R12 NATIVE UPLOAD CONTROL PASS. A failed control,
missing raw payload, timeout or any leakage is a failed test to diagnose, never
permission to use the engine unmediated. Next: mediated native resume and
cancellation, external-route isolation design and independent review, then
remaining acquisition-to-quarantine handoff. Production remains disabled,
master and active installation untouched. Rollback: revert this feature-branch
commit.

## Operator acceptance (25 Dec 2026, America/Sao_Paulo)

Launcher operator terminal receipt for commit 7e360537da39862a6c185ed44e224ddbe6505871:
R5e R12 NATIVE UPLOAD CONTROL PASS. Both unfiltered controls delivered
16384 bytes; both guarded challenges rejected the actual native PIECE with
zero delivered bytes. Challenged synthetic piece SHA-256:
e9d59d409c63c8b0f896bf79ba5d2d2b36642d5d113ebedcfa1be828336544cf.
GitHub validation 51876910148 and Foundation 51876910161 both passed.
This proves the isolated paired fixture, not production containment or
mediated resume. Next checkpoint: R13.
