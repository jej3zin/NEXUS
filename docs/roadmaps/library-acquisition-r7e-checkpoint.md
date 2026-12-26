# NEXUS v1.2.4 — R7e native-to-scanner sequential integration

Parent a3ba94c9638a2f16aae61e51a921b8033a01fd17. Draft PR #148, branch
feature/v1.2.4-content-acquisition. No merge, release, production policy
change or public network authorization.

## Change

Optional --scan-after mode on the previously qualified R7d runner.
The host creates a fresh private synthetic directory (mode 0700, exact
device/inode, no symlink, optional approved physical ext4 parent). The
capped native unit receives only that newly created directory, checks
it is empty and matches the root binding; otherwise R7d behavior remains.
R7b/R7d returns the actual verified native Receipt and persists it once
in a private bounded JSON record after successful native resource checks.
No handoff is reinvented; the original DB, checkpoint, quarantine item
and bytes are retained. After native service exit and cgroup collection
the host reads the exact returned receipt, reopens the existing DBs,
checks fixture digest, revision, pending object, original partial binding,
and queued contender. A fresh Guardian grants only existing read/scan/
review/evaluate actions for this private harness; the existing receipt-
bound workflow hashes and seals the exact object again. The native copy
is expected to produce suspicious (no detection is not proof of safety)
with pinned CVD identity; review intent is recorded and release blocked.
Exact original/stored file identity and bytes, receipt, job/checkpoint
state and audit are checked again. Simple synthetic receipt tampering is
refused; this is not a defense against malicious same-UID or kernel attacks.

Native and scanner services for this invocation run sequentially, not
simultaneously; no global exclusion against other unrelated acquisition
runs or production scheduling is claimed. Scanner keeps its independently
qualified resource profile, native keeps R7d profile. The deprecated
CPUAccounting=yes property (ignored by Launcher systemd) was removed;
CPU quota verification and kernel cpu.stat remain. Success deletes only
the new private synthetic root. Failure preserves evidence where available
and never starts scan after failed service collection. No automatic
recovery/retry, scanner marker removal, external download, real content
or release.

## Development verification

Four new cases: actual synthetic protocol child crash/resume then exact
receipt-bound scan with substituted scanner; forged item receipt denied
before scanner; orchestration waits for successful service return before
scan and cleans fresh temp root; failure never invokes scan or deletes
root. Existing resource and native crash suites passed (9 tests each).
Targeted library regression: **263 passed** on each of Python 3.12.16
and 3.13.5 (25 modules; three pytest-only modules excluded as before).
Changed Python files compiled. Actual
systemd/bwrap/libtorrent/ClamAV sequential integration and physical ext4
must be independently qualified on the Launcher.

## Acceptance

Fetch this exact head, full library pytest, then from ordinary host user:
  /usr/bin/python scripts/qualify_library_acquisition_resources.py --fixture-filesystem --scan-after

For physical ext4 substitute --data-dir /absolute/approved/non-root/ext4
for --fixture-filesystem. No sudo, no separate unshare. The selected
volume must pass inspection and be writable. Native phase runs the
previous crash/recovery/contender/cgroup checks and records actual
receipt; host scanner proceeds only after unit/cgroup collection.
Required final verdict R7e NATIVE SCAN FIXTURE PASS or
R7e NATIVE SCAN PHYSICAL EXT4 PASS. Exact 65536-byte native fixture,
same SHA-256/receipt, suspicious with pinned CVD identity, original
and quarantine object preserved until fixture teardown, blocked release,
audit and scanner idle. No real network transfer or positive clean
qualification. If physical option is not chosen, physical ext4 remains
pending. No production broker or public-network grants in this revision.
