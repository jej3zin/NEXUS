# V1.2.6 R2 — Guarded immutable SRT derivative bundles

Parent 89f3eae4bada268582eb084331a33e11ea11191b; PR #150 draft.
R1 Launcher exact revision: 790 passed, 728 subtests passed, 25.20s.
No merge or production policy/runtime activation authorized.

R2 is an internal SRT proposal store, not translation, language detection,
source security attestation or release. Reuse existing UUID and mount
pinning (root device rejected), directory traversal and capacity checks,
independent Guardian admission/epoch and private worker-directory lease.
Trusted controller scope selects existing original subdirectory under
Library and separate owner-private Library/Derivatives subdirectory.
No implicit mkdir of configured roots or fallback to NVMe. Exact
inventoried source inode, timestamps, size, path and SHA-256 bound to
one-use separate eligibility approval and expected derivative SHA-256.
Trusted controller must independently determine source eligibility; the
approval binds its evidence digest, not scanner verification or licensing
proof. A blanket eligibility allow is deliberately insufficient.

Read original via O_PATH nofollow then read-only descriptor, regular
single-link file, bounded exact byte reads, same device and mount at
each component. Reject traversal, symlinks, foreign mounts, FIFO, hard
links, excluded quarantine/derivative path segments, unexpected size,
identity or hash. Re-read exact source hash after stage verification,
recheck original visible inode/directory identities and volume/store
binding before publication. Original never opened for mutation.
R1 parser and output digest recomputed from source/proposals; timing
preserved. Manifest includes exact intent digest, source/output hashes,
eligibility reference, source language claim, target, cue count,
producer version, mandatory review. No source path, subtitle text in
manifest, token, or approval authority persisted.

Stage a fresh private .pending-<random> directory and exclusively
create subtitle.srt and manifest.json, fsync both and directory;
verify bounded complete bundle and exact hashes/provenance. Check source
again, re-enter Guardian final publication lease, revalidate mount/paths
and stage inode/file stamps. Linux libc renameat2 RENAME_NOREPLACE
publishes both files atomically under manifest SHA-256 directory name;
unsupported syscall/filesystem fails closed. Fsync parent after rename.
No override of existing version even if empty; repeated exact intent
refused, distinct verified output yields separate version. Capacity
reserve configured; cooperative 30s check between operations, not a
hard guarantee on blocked kernel I/O. Owner-private directory and
cooperative controller are trust boundaries; no same-UID/root
adversary or power-loss qualification. Reads do not imply release.
Output review mandatory even if structurally valid.

Explicit INSPECT verifies exact historical bundle hash/provenance, not
current source eligibility or playback/sharing permission. RECOVER
is passive, bounded to 1024 entries: report candidate staging names
and completeness; no promotion/deletion or automatic retry. Busy worker
blocks recovery. Interrupted attempt may leave incomplete bundle;
fresh authorization may create a distinct stage. After rename but
before fsync failure, visible version can be structurally inspected,
not declared durably committed until successful publication. Physical
ext4 for this flow, actual disk disconnect, power-loss, resource
caps for native engines, semantic translation and model work remain
pending. Existing acquisition/quarantine ext4 qualification unchanged.

Tests exercise real Linux file/dir descriptors, fsync, atomic no-clobber
rename, private permissions, exact intent/token denial, cancellation,
STOP, contention, tamper, source replacement, symlink/hardlink/FIFO,
bounded recovery, actual child SIGKILL after staged file persistence,
fresh authorization/retry and original preservation. Only volume
discovery substituted on development filesystem. No actual user files.

Development verification: all 11 focused unittest methods passed on
Python 3.12 and 3.13; changed Python modules compiled. Final partial
workspace regression 33 unittest modules, 356 collected, 355 passed,
1 skipped (actual Foundation app absent), 16.951s. Three pytest-only
modules excluded due to absent pytest; full Launcher suite and CI pending.
