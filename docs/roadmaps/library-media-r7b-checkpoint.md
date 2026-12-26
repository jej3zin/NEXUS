# V1.2.6 R7b — Native reviewed SRT fixture on explicit physical ext4

## Previous independent evidence
R7a Launcher reported 871 passed, 923 subtests, 28.59s at
6ff19fb4480d8f916a7c120825667b3ecf994bbe. R6c real queue resource
and revocation evidence and its cue-3 semantic error preserved.
Portuguese ASR remains unqualified; no automatic language detection,
dubbing, real media playback or production authority.

## Qualification mode
Explicit --queue-fixture --data-dir <mount> --expected-uuid <UUID>
on the existing translation native qualification script. Requires
a non-root whole ext4 data mount with exact UUID, canonical path,
pinned device/mount identity, writable capacity and 64 MiB reserve.
Preflight before launch, again inside service before writing, after
workflow, and after unit collection. No volume repair/remount,
sudo, formatting, or writes to old acquisition/quarantine stores.
Creates two new uniquely named private directories only:
Library/nexus-r7b-<random>/ (Originals, queue, Guardian audit)
and Library/Derivatives/nexus-r7b-<random>/ (immutable sidecar).
Creates Library and/or Derivatives parent directories if absent;
refuses symlink, other owner, unsafe shared-parent mode, mount
crossing or existing fixture leaf. Root and leaf identities pinned
during creation; no destructive cleanup; retain both synthetic
directories even on failure for owner inspection. Same-UID malicious
mutation is outside cooperative private-directory trust model.

Run prior exact 4+1 fixed authored SRT through fresh isolated native
Ollama, persist first checkpoint on physical ext4, STOP after second
request send and resume only missing batch after DB reopen. Source
written exclusively, file/parent fsync, exact source stamp and bytes
checked over entire workflow. Keep the previously qualified 5 GiB,
100% one CPU, zero swap, 96 tasks and 300s service limits; no GPU or
network. Verify exact model/engine unchanged and no remaining group
processes as before.

After queue completion, use five fixed authored PT-BR reference
decisions (including correct present tense "Alice lê o livro.").
This is explicitly synthetic-reference qualification, NOT automatic
human approval or semantic assessment of new model outputs. Owner
consent to the physical test authorizes these specific fixture
decisions only. Prove absent review token denial before writes;
create both exact intent tokens using isolated fixture Guardian,
then guarded review handoff, pinned original, atomic no-clobber
schema-2 sidecar, independent inspect and audit. Check exact reference
text/timing/hash, machine candidate and review identities, exact
source bytes/inode/mtime/ctime and sole immutable derivative.
Report changed indices and evidence digests, retain checkpoint raw
envelopes only in new private fixture DB. Authored synthetic source
eligibility is not antivirus or license attestation. SRT text only;
no private user media or actual ASR pipeline. Review remains required
and production_qualified false. R6c temporary default remains
unchanged; --data-dir never falls back to fixture storage.

## Development verification
93 media unittest methods on Python 3.12.16 and 3.13.5, including
four new tests: unique private leaves, existing sentinel unchanged,
symlink/unsafe shared parent refusal, wrong UUID/mount rejected
before writes, full queue/correction/sidecar chain with mocked native
runner and substituted volume identity, real private filesystem
and SQLite/Guardian operations, exact reviewed output and no source
replacement. No physical ext4 or live inference in development.
Partial library regression: 44 modules, 430 collected, 429 passed,
one skipped (full app absent), 20.777s; same 3 pytest-only scanner
modules excluded. Expected negative-path R7e diagnostic not a
failure. 44 translation methods rerun both runtimes after additional
whole-workflow source stamp check. Launcher independent physical
native qualification and subsequent full backend regression pending.
No master integration or production grants. Rollback by reverting
script, qualification tests and this checkpoint; no production schema
migration.
