# NEXUS v1.2.5 — R3 exact read-only candidate matching

Parent 472b747be6ed63d5575cc820e87e2adff401789e; draft PR #149,
feature/v1.2.5-library-seeding. Owner Launcher R2: 733 tests and
578 subtests passed in 19.03 s; NEXUS validation and NEXUS Foundation
CI workflows succeeded.

## Scope and invariants

Independent LOOKUP and MATCH permissions in addition to READ; no
default grants or routes. Match requires all three and a current,
unexpired inactive plan revision. Trusted controller supplies the
configured volume UUID, mountpoint and explicit original content
subdirectory (Library/<subroot> or Seeding/Original/<subroot>). No
recursive disk scan, title/name guessing, automatic choice, detached
volume access or broad root read. A bounded indexed catalog lookup
returns <=16 exact SHA-256/size candidates under that root, otherwise
fails closed. Caller selects one exact catalog path. Catalog and plan
are separate existing private durable SQLite databases. No new DB
schema, mutation or persistent approval. Catalog license fields are
not evidence and deliberately do not grant eligibility.

Reuse qualified canonical v1 info-only parser; only single-file
envelopes, 16 KiB pieces, existing plan's <=512 KiB size and exact
metainfo SHA-256. Multi-file envelopes (even a single entry),
extensions, trackers, web seeds, bad names and unsupported sizes
are refused. Read selected regular file only through pinned volume
and no-follow descriptor walk; reject root-device aliases via
existing volume checker, foreign/nested mounts, hardlinks, symlinks,
special files, traversal and reserved security/quarantine/pending/
incomplete path components. Check exact catalog inode, size and
mtime/ctime, then every piece hash (protocol SHA-1) and independent
full SHA-256 from the same reads. Recheck descriptor, inode, ancestor
identity, visible leaf, pinned mount, EOF, catalog row and plan
revision. Catalog metadata and file name alone never prove identity.
Filesystem reads outside the short Guardian publication lease;
cancel, stop, epoch change, absolute plan expiry and cooperative
30-second elapsed deadline checked throughout. A blocked kernel I/O
may outlast a cooperative deadline; no native I/O timeout attestation.

Returned Match contains digest references, revision and count, not
bytes, file handle, authority, rights proof or malware verdict.
It is a historical observation, not a guarantee that a mutable
file still matches after return. A later worker must independently
reverify and bind exact pinned/sealed bytes, current storage,
security, rights and newly authorized upload/peer/budgets. Positive
security and rights evidence are still unqualified; match
eligible_for_upload is always false; no VERIFIED/SEEDING state
promotion, public networking, upload, quarantine release or live
data modification. Trusted configuration and cooperative local
processes assumed; not proof against malicious same-UID/root actors.

## Validation

17 focused tests passed independently under Python 3.12.16 and
3.13.5. Fixtures use synthetic bytes, real Guardian and file-backed
SQLite, actual Linux file descriptors and piece verification;
physical volume discovery/mount identity is substituted. Positive
exact match with different name; exact hash and piece mismatch;
multi-file/metadata rejection; bounded catalog, separate permissions,
bad scope, hardlink/FIFO/symlink refusal before reading; stale revision,
expiry before/during read, cancellation, stop, changed catalog/schema,
revision, ancestor and mount; absence of volume/candidate. Original,
catalog and plan unchanged by successful match. No network exercised.

Broader partial-checkout unittest: 305 tests collected in 29 modules;
304 passed, 1 skipped on Python 3.12.16; 301 passed, 4 skipped on
Python 3.13.5. Skips concern missing full app and FastAPI dependencies;
three pytest-only files excluded. Both changed modules compiled.
Launcher full-library pytest and R3 CI pending. Physical ext4
qualification remains deferred; do not remount the user's read-only
volume. Next R4: separately authorized synthetic upload adapter with
isolated generated data; no real peer or user file upload.
