# V1.2.6 R7a — Exact human review and guarded sidecar handoff

## Independent Launcher R6c evidence
Owner reported 865 passed, 920 subtests, 28.44s, exact head
905ae3a00c430dca51c790ae6c846832820add43. Real first batch committed,
Guardian STOP after second request send, no second checkpoint,
reopened DB, only missing second batch resumed. Five cue times and
original exact bytes preserved. Exact model/engine unchanged and
systemd unit/cgroup collected. Wall 165.135s, job CPU 163976661us,
peak 3332251648 bytes (~3.10 GiB), 30 tasks, zero swap,
1512 throttled periods, no ceiling/OOM or remaining descendants.
Original model and resource profile from R5c1 preserved.
Plan 4c12f62185fe28cf4d08047212727d5aa6dbf2756ce9a885bcfa41070410c548;
source f49ad2cd99ff4fe40b22b21c68d27e9d70ae06c45a39ff6dddbeb3aa3f2828c7;
output 349972adf1c895774f6121b050911b315ff099f121de533e3aeb15eb6d1839eb;
envelopes 9a43330e26ab2d10e723d2514a48e109dfc6058690f21ec5979408c65441798f
and e1bc322539842eea424af216d4e835a8b8c7ff298ad7c876ec62304.
Structure/resources PASS, semantic review required. Four cues read
correctly in PT-BR, but cue 3 "Alice reads the book." was translated
"Alice leu o livro." (past instead of present); correct proposal is
"Alice lê o livro." No advisory flags appeared. Do not claim general
accuracy or relax the existing literal/structural gates. Prior
Portuguese ASR failures remain unqualified.

## R7a implementation
Completed checkpoint review identity binds exact plan, ordered
envelope digests and candidate output SHA. Trusted controller must
explicitly supply a final decision for EVERY cue in order (accept
machine text verbatim or correct it); original times and source SHA
are rederived from exact source. Candidate identity checked again
when preparing and before publication. Review evidence hashes
candidate identity, exact source/final output and changed indices;
no user text written to audit log. New optional reviewed intent
binds review evidence, exact source inventory, source eligibility,
output, language and destination to two independent one-use Guardian
approvals: source eligibility and translation review. Review policy
must explicitly be APPROVAL_REQUIRED, never ALLOW; no autoapproval.
Both approvals consumed before filesystem staging; original Guardian
epoch/cancellation propagated through the existing pinned source,
private directory, no-clobber, fsync and short publication gates.
Reviewed schema-2 manifest contains review digest in addition to
source eligibility and output digest; schema-1 legacy proposal
format and exact scope remain unchanged. Both continue to be
review-required, not production-qualified. Inspection checks exact
manifest/output. A digest records exact reviewed intent, not proof
of human identity or semantic correctness. No public reviewer
interface, no production grants, no automated publication or
release. Low-level R2 manual proposal path remains dormant and
not a translator approval path. Full reconstructable review evidence
requires retained checkpoint ledger and chosen derivative; schema-2
sidecar stores digest, not a second copy of raw model envelopes.
No private media, native inference, physical ext4 or production
data writes in development. R7b should qualify complete synthetic
native source/translation/review/sidecar chain on consented physical
ext4, then full regression and audit before integration.

## Development verification
89 focused media unittest methods on Python 3.12.16 and 3.13.5,
including six new review tests. Real SQLite and synthetic private
files; physical volume discovery substituted, actual filesystem
atomic publication and Guardian real. Correct cue tense, exact
candidate/output/manifest binding, explicit complete decisions,
changed envelope with identical text, independent tokens and
revocation, no approval bypass for reviewed intent, source mutation,
legacy R2 existing tests preserved. No actual model call.
Partial library regression: 43 modules, 426 collected, 425 passed,
one skipped (full Foundation app absent), 20.560s, exit zero.
Same three pytest-only scanner modules excluded as R6c; expected
R7e negative-path diagnostic is not a failure. Launcher full
library regression pending. Rollback by reverting the exact
review/optional manifest changes, tests and checkpoint; no production
DB or filesystem migration.
