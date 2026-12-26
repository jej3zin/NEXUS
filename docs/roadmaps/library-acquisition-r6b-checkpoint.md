# R6b — Job-bound native synthetic transfer and quarantine

NEXUS v1.2.4; draft PR #148; branch feature/v1.2.4-content-acquisition.
Parent ca8fd93e2abae709daf84203aa68a789802bd2f5.
25 Dec 2026 (America/Sao_Paulo).

## Implemented

- Explicit internal library.acquisition.torrent.native.fixture admission
  requires the relay, storage, handoff and quarantine-stage permissions
  independently. No default grant, public API, broker, peer discovery or
  arbitrary command launcher. The fixture controller supplies a trusted
  process callback, not user-controlled executable code.
- Bind exact QUEUED revision, protocol, immutable metainfo, source digest,
  peer ID, expected whole SHA-256, policy digest and byte budget. Only v1
  single-file, 16 KiB pieces and <=512 KiB fixtures are supported. Check
  private DB identities, pinned partial directory and quarantine destination,
  disk capacity, prior checkpoint and revision budget before opening sockets.
  Errors after active admission retain TRANSFERRING for explicit recovery.
- One cooperative acquisition DB directory lease spans START, native worker
  and transport teardown, durable storage append and quarantine handoff.
  Refactor R3/R6a private owned primitives to reuse the existing lease;
  standalone public gates still acquire theirs. All publications use one
  original Guardian epoch and the entire action set. STOP then RESUME during
  a session does not renew that authorization. No automatic retry or cleanup
  of persisted acquisition bytes.
- Existing download-only outbound native profile remains unchanged. The new
  bound inbound profile additionally requires the exact synthetic peer ID and
  info hash; each complete fixture piece is validated against v1
  metainfo and only one copy of each is accepted. Unknown inbound messages,
  duplicate/corrupt/incomplete pieces, wrong peer or whole SHA-256 fail closed.
  The relay produces a bounded exact-byte witness only after the stream ends
  and its buffers drain. This is not a general BitTorrent peer implementation.
  Its one-block-per-piece restriction is intentionally conservative.
- The trusted isolated worker must terminate and produce the same complete
  bytes. The controller pins the worker's regular output and checks exact size,
  inode/stamps, mount and content, without following links. Bounded reporting
  pipes, prompt cancellation polling, process and transport teardown remain
  part of the fixture harness. Existing R14 decoys run on each real launch.
- Reuse R3 durable checkpoint and R6a independent stored-object verification.
  Final acquisition state QUARANTINED is not a safety verdict; the object is
  PENDING scan. Original bytes retained. Existing saved prefixes are verified
  and only the missing suffix is appended to the durable partial, but this
  fixture implementation *redownloads the complete payload* for independent
  relay evidence; efficient disk-rechecked network resume was qualified
  separately by R13, not integrated into this job pipeline. On recovery with
  a durable handoff intent, retry the same receipt without launching the engine
  or duplicating the item.
- Rename scanner test helper TestGuardian to _TestGuardian to avoid pytest
  attempting collection; it is used by RecoveryTests, not an omitted test.

## Development evidence

Python 3.12.16 and 3.13.5: 214 targeted library unittest cases passed each.
17 new native job cases cover exact relay->storage->quarantine, permission and
  stale binding denial, lease and volume refusal, peer identity and corrupt/
  duplicate pieces, full digest mismatch despite valid pieces, absent relay
  witness, tampered worker output, replaced destination, one-use relay,
  Guardian revocation and explicit requeue, STOP/RESUME epoch refusal,
  recovery contention, saved-prefix suffix append, reserved-intent retry.
  The integrated controller test uses a real subprocess and anonymous Unix
  transport with a simulated native client and substituted decoys/volume;
  it exercises cancellation on outstanding request, full replay and
  quarantine receipt. Eight repeat focused-suite runs passed. This is not
  actual libtorrent or actual bwrap evidence. Scripts compile; direct host
  invocation is refused before filesystem qualification. Three pytest-only
  modules excluded from local unittest run (pytest not installed); full CI
  and Launcher regression pending for R6b. R6a full Launcher pytest passed.

## Operator qualification

Run inside a newly isolated outer network namespace; bwrap creates the inner
worker namespace. No sudo, external connections, production files or persistent
installation. Choose an existing writable directory on a separately mounted
ext4 data volume to qualify the physical path (root disk refused):

    export NEXUS_HOST_NETNS="$(readlink /proc/self/ns/net)"
    export NEXUS_FIXTURE_DIR="/absolute/existing/data-directory"
    unshare --user --map-root-user --net bash -c '
        set -Eeuo pipefail
        ip link set lo up
        timeout 180s /usr/bin/python scripts/qualify_library_torrent_job.py --data-dir "$NEXUS_FIXTURE_DIR"
    '

Expected marker: R6b NATIVE JOB PHYSICAL EXT4 PASS. The explicit
--fixture-filesystem option instead substitutes volume discovery and reports
R6b NATIVE JOB FIXTURE PASS; it does not qualify actual ext4. The test creates
and removes only its own private synthetic fixture directory. It first
revokes Guardian while the real native client has an outstanding request,
verifies no receipt/checkpoint and released lease, then explicitly recovers,
requeues, and verifies an exact native transfer into durable quarantine.

## Remaining boundaries

This is a trusted synthetic topology, not a production sandbox attestation.
The controller supplies the approved fixture process; no public peer broker,
resource cgroups, production policy registry, multi-file handoff or hostile
same-UID/privileged disk writer protection. A process crash before partial or
quarantine metadata commit can leave isolated orphan/unmatched bytes; do not
silently discard or overwrite. Actual volume identity changes require
supervised recovery. Capacity checks are admission, not physical reservations.
No production network, upload/seeding, automatic release, merge or deployment.
R7 continues adversarial qualification, resource benchmarking, production
policy integration only within separately authorized scope.

## Operator receipt

Launcher at exact 455f815a98454b1937e18528e74bae29f2df7ec6:
659 passed, 342 subtests passed, no warnings or failures, 12.44 seconds.
Actual libtorrent/bwrap native job cancellation and fresh authorized replay:
R6b NATIVE JOB FIXTURE PASS. Independent SHA-256 matched
ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d;
one pending quarantine item, original unchanged, Guardian audit and leases
released. Operator selected explicit fixture-filesystem mode. Physical
ext4 volume discovery not qualified. Visible ext4 targets were / and
/mnt/nexus-r8-ext4, but no data directory was selected.
Both CI workflows succeeded: NEXUS validation 51882147100 and NEXUS Foundation
51882147137. R6c supersedes the full-fixture replay with verified prefix resume.
