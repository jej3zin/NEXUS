# V1.2.6 R4b4 — Explicit known-Portuguese synthetic gate

2026-12-26 (America/Sao_Paulo), PR #150 draft,
feature/v1.2.6-library-media, parent bee161dc9bf4075f519141ee5cf611f13c49239d.
Base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.

## Observed Launcher R4b3
The explicit Portuguese diagnostic completed successfully, not qualified
for automatic language identification or production. Base Q8_0
c577b9a86e7e048a0b7eada054f4dd79a56bbfa911fbdacf900ac5b567cbb7d9
(81768585 bytes); engine
09dab62535ac5ac89f68b6f274ae3c407af709d3f9dbc12dc4799b480e06f329.
Same 141288 samples, PCM
591d4847fd4bee0832be2cc9dfbb7eaf3d5b9a11f1b7bec01b6a780424601ef1,
WAV fa41f3acfb172199ace3bb471c8cb59d9ecc8386595360f37b9a6cf4c9e2a6e1.
Explicit UTF-8 produced exactly the same padded PCM; no observed
encoding effect in this sample. Forced pt reported pt, two cues, 4/20
word errors (20%, within unchanged 35% gate), 16.704s. Automatic Base
run detected es and 13/20 word errors (65%); automatic Tiny run
detected la and 16/20 (80%). Both English automatic runs had 0/20.
Forced language is a provided input, not independent language detection.
No general real-voice quality or accuracy conclusion.
Group memory peak 445059072 bytes (~424.4 MiB), swap 0, tasks 10,
CPU 9267782 us, wall 18.588s; service runtime 19.134s. Exact artifact
preservation, network/filesystem isolation, resource caps, no
ceiling/OOM events and descendant/unit/cgroup cleanup passed.

## Implementation and acceptance
Independent --qualify-known-pt mode: two fixed Portuguese synthetic
phrases, original unchanged and a second authored phrase with
different vocabulary. Each must use explicit pt, report pt and meet
the unchanged per-fixture 35% word error gate; no averaging or
fallback. Each reports fixture ID, requested/reported language,
counts, hashes, review requirement and false automatic/production
qualification flags, not transcript text. Both must complete under
existing sandbox and resource gates, and the unit must be collected,
before the explicit known-Portuguese PASS marker. Error, cancellation
or incomplete evidence fails closed. The original two-fixture auto
gate and diagnostic mode remain available and unchanged in meaning.
The new CLI option is mutually exclusive with diagnostic mode. No
arbitrary user-provided media, auto-download, network, GPU,
translation, database publication or production routes. No altered
memory/CPU/task/time caps. Host /usr dynamic dependencies remain
read-only but not independently pinned. Use existing exact Base Q8_0,
no additional download. This new gate is separate experimental
evidence, not a substitute for automatic qualification.

## Development verification
24 focused unittest methods on Python 3.12.16 and 3.13.5, all passed.
Mocked pipeline exercises successful and failing two-phrase gate,
original reference preserved, explicit pt only, no automatic success,
cancellation after first report and scratch cleanup. Tests also
cover unchanged 35% threshold, language mismatch, independent
auto/known modes and sandbox argument propagation. Partial
development regression: 36 unittest modules, 386 collected, 385
passed, one skipped (full application absent), 19.414s, exit zero.
Three pytest-only modules excluded (pytest absent):
test_library_scanner_input, test_library_scanner_snapshot,
test_library_scanner_workflow. Expected R7e negative-path message is
not a suite failure. No native model execution in development.
Launcher homologation pending; production/automatic language remain
unqualified. No merge, activation or release changes. Roll back via
revert of isolated source/test/checkpoint changes; no schema changes.
