# NEXUS v1.2.4 — R7c confirmed acquisition scanner boundary

Parent ed54a8924e5ce317807db59ed938227b7fc76072, branch
feature/v1.2.4-content-acquisition, draft PR #148, no merge or release.

## Scope and implementation

Internal qualification adapter for a durable confirmed acquisition receipt
and the already existing pinned CVD scanner. Requires independent acquisition
READ and quarantine SCAN authorizations and the original Guardian epoch.
Takes cooperative exclusive DB directory and quarantine directory leases in
handoff order. Reads the exact schema, confirmation event, job revision,
checkpoint, reserved target identity, unique receipt and source link. Checks
the entire binding before scan start, before the scanner call, and on both
sides of evidence insertion in the publication transaction. Existing generic
scanner verifies the stored object, seals a snapshot and rechecks inode,
mapping and hash before publishing. No new default permissions or public
route, no change to existing ordinary quarantine SCAN access, no production
START or release. If interrupted after START, existing scan recovery remains
required. The original acquisition partial is not reopened by this adapter:
the exact confirmed quarantine copy is independently verified.

This is cooperative coordination, not cross-database ACID or protection
against malicious same-UID processes. No proof of clean content. Review
intent and release evaluation are separate actions; release remains blocked.

## Verification

Ten new focused tests: exact receipt and blocked review, torrent receipt,
same-hash wrong job or stale/spoofed receipt, independent permissions and
worker contention, missing confirmation history, wrong target, link mutation
during scan and during insertion (rollback), stop/resume epoch revocation,
pre-start cancellation. Real SQLite, Guardian, files, seals and leases;
synthetic scanner and volume discovery. Python 3.12.16 and 3.13.5 targeted
library unittest regression: 251 each (24 modules), excluding three
pytest-only modules (scanner_input, scanner_snapshot, scanner_workflow);
compiled all changed Python. Smoke-tested the new harness with real
loopback HTTP, durable DBs, handoff, sealed data and review, substituting the
scanner and scanner-idle check; both synthetic verdict branches and audit
passed. No real ClamAV or systemd sandbox evidence from this environment.

## Launcher acceptance

Run the full library pytest on this exact revision, then
`timeout 300s "$PY" scripts/qualify_library_acquisition_scan.py --fixture-filesystem`
(or `--data-dir /absolute/approved/non-root/ext4`). Normal user, original
host namespace; the scanner launches its own rootless sandbox under the user
service manager. Two bounded loopback-only synthetic HTTP fixtures, one
harmless and one standard harmless EICAR antivirus test string. Require
verified CVD identity, suspicious/detected respectively, exact retained
bytes, release blocked, scanner idle, two distinct receipts and audit.
Expected R7c ACQUISITION SCAN FIXTURE PASS or R7c ACQUISITION SCAN PHYSICAL
EXT4 PASS. Private fresh directory deleted on success; preserved on
failure for diagnosis (may contain EICAR test string). Do not clear scanner
admission markers manually. Run only with no existing scanner units.

This combines actual HTTP handoff with scanner on Launcher; actual native
torrent handoff was independently tested in R7b and its receipt shape is
exercised here by synthetic torrent test. No claim that native acquisition
and actual scanner were exercised in one uninterrupted run. Physical ext4
still requires owner-selected mount; production resource budget, public
network broker and final independent acceptance remain pending.

## Launcher receipt — 2026-12-26

Exact head adfdf3ad5e2056d971558168557c00eeea5c19c8; Python 3.12
full library pytest: 696 passed, 349 subtests passed in 15.28s.
Operator reported R7c ACQUISITION SCAN FIXTURE PASS. Actual ClamAV 1.5.5,
pinned signatures
cvd:main63:daily28221:bytecode339:sha256:5582e05cc1e8cd4380ffbb2425f6c3fe441def22297f39956a1aa249b3fefe82.
Both suspicious and detected classifications preserved exact receipts,
evidence and originals; release blocked, two quarantine objects, two
evidence records, Guardian audit and idle scanner after each. Volume
discovery substituted, physical ext4 not qualified. Both PR workflows
completed successfully (Foundation 51888199398, validation 51888199364).
R7d corrects optional physical-volume relative paths before exercise;
the completed fixture-mode result is unaffected.
