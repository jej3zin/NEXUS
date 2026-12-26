# R6c — Durable verified native prefix and efficient resume

NEXUS v1.2.4; draft PR #148; branch feature/v1.2.4-content-acquisition.
Parent 455f815a98454b1937e18528e74bae29f2df7ec6.
25 Dec 2026 (America/Sao_Paulo).

## Scope and acceptance

Supersede R6b's full replay of a partially retained native torrent fixture.
Retain the existing single-file v1 synthetic profile (16 KiB pieces,
<=512 KiB), original Guardian action set and epoch, cooperative DB lease,
read-only source provenance, and fail-closed quarantine. No external peer,
production download, upload/seed, policy grant, catalog release or merge.

- Relay validates each incoming complete piece, whole digest at completion,
  and exact fixture peer identity. A progress witness contains only the
  contiguous prefix ending on a piece boundary; out-of-order verified pieces
  beyond a gap are not yet durable. The trusted coordinator polls the
  witness on its SQLite owner thread. No worker-provided bytes/path/offset
  can authorize a checkpoint. Storage fsync, readback and checkpoint event
  reuse R3 under the original Guardian epoch and lease.
- Publish at most a proper prefix while the worker is active. A complete
  checkpoint is published only after the full relay witness matches the
  exact independently read native worker bytes. If revoked, no further
  publication; previously committed bytes remain. A crash or stop concurrent
  with a file write can leave unmatched bytes, which are rejected rather
  than truncated or silently adopted.
- Resume requires explicit recovery/requeue and fresh authorization. Check
  checkpoint path/inode/stamps, stored SHA-256 and every retained piece
  against immutable metainfo; refuse a mismatched or non-piece-aligned
  prefix. A full checkpoint with matching fixture digest needs no network
  transfer; use existing R6a verified handoff. Existing durable handoff
  intents still retry without launching or duplicating a quarantine item.
- Supply only the verified prefix to the trusted isolated worker. Its private
  synthetic file is zero-extended to expected size (not the durable file).
  Create a fresh native session without fast-resume data or seed/no-verify
  flags; wait for native disk checking to establish precisely the expected
  piece set before connecting to the loopback relay. The independent wire
  path rejects requests/cancels for retained pieces and any incoming duplicate
  or retained piece. Finish only when all missing pieces are present and
  combined SHA-256 matches. Append only missing bytes to storage, then
  perform exact R6a handoff; one pending quarantine item, original retained.
- The controlled physical harness first serves exactly the two initial 16 KiB
  pieces and holds an outstanding missing-piece request. Owner-thread
  checkpoint must durably commit 32768 bytes before Guardian revocation.
  Close/reopen both SQLite connections and recheck checkpoint and absent
  quarantine receipt. Recover/requeue explicitly, recheck the disk seed in
  a fresh native session and transfer exactly the remaining 32768 payload
  bytes. Source ledger rejects duplicates/gaps; preserve R14 real isolation
  decoys, process/transport teardown and Guardian audit.
  Protocol overhead is not counted as content bytes.

## Development evidence

Python 3.12.16 and 3.13.5: 226 targeted library unittest cases passed each.
12 new cases (8 job, 4 inbound wire): persisted prefix then revocation and
fresh missing-only resume, stale epoch, owner-thread checkpoint and no whole
checkpoint without worker witness, wrong-piece checkpoint despite correct
stored digest, unaligned checkpoint refusal, full checkpoint without launch,
retained request/unsolicited piece denial, gap and short last piece handling,
incomplete peer stream, and invalid prefix. Existing real-child synthetic
controller test now exercises 32768+32768 bytes in two sessions with the
simulated native process. Eight repeat focused runs of 25 cases passed;
DB-reopen harness then revalidated. Compiled changed modules. Actual native
engine and bwrap network isolation cannot be run in this cloud executor;
three pytest-only modules excluded from targeted unittest run as previously.
R6b full Launcher tests and actual fixture native flow passed.

## Launcher acceptance

Same operator-created separate outer network namespace and inner bwrap
as R6b. Existing script is revised in this candidate:

    export NEXUS_HOST_NETNS="$(readlink /proc/self/ns/net)"
    unshare --user --map-root-user --net bash -c '
        set -Eeuo pipefail
        ip link set lo up
        timeout 180s /usr/bin/python scripts/qualify_library_torrent_job.py --data-dir "$1"
    ' bash /mnt/nexus-r8-ext4

Only select the above known ext4 mount if it is a writable, approved test
directory. Root disk refused; no sudo. Explicit --fixture-filesystem mode
instead qualifies the actual native path with substituted volume discovery.
Markers: R6c NATIVE RESUME PHYSICAL EXT4 PASS or R6c NATIVE RESUME FIXTURE PASS.
Expected retained and resumed payload sizes: 32768 bytes each; final SHA-256
ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d.

## Limitations

This is fixture-only contiguous-prefix resume, not arbitrary sparse piece
checkpointing, multi-file resume, crash-atomic recovery, hostile same-UID
sandbox assurance or production public transport. Verified out-of-order pieces
after the first gap can be re-downloaded because they were not checkpointed.
Physical filesystem discovery pending until explicit ext4 pass. Native
integration qualification pending on Launcher; no merge or policy changes.

## Operator receipt

Launcher at exact bf2671e2c13b218d260d3817d33f8e9412999a3b:
671 passed, 345 subtests passed, no failures or warnings, 13.55 seconds.
Actual libtorrent/bwrap integrated fixture: R6c NATIVE RESUME FIXTURE PASS.
32768 verified bytes committed before Guardian revocation, preserved after
DB reopen; fresh native disk check requested only remaining 32768 bytes.
Whole SHA-256 ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d,
exact retained original, one pending quarantine item, Guardian audit and leases
released. This is 50% of the content bytes on the second attempt, not a
measurement of protocol overhead or general network throughput. Explicit
fixture-filesystem mode; physical ext4 discovery not qualified.
CI runs 51884459090 (validation) and 51884459095 (Foundation) were still
in progress when preparing R6d.
