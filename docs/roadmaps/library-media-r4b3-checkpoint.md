# V1.2.6 R4b3 — Separate Portuguese decoding from automatic identification

2026-12-26 (America/Sao_Paulo), PR #150 draft,
feature/v1.2.6-library-media, parent 65941089e3629cf4c84c6ba9cf039dfe5b49485a.
Base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.

## Observed Launcher R4b2

Owner authorized one-time official Base Q8_0 download, independently
verified SHA-256 c577b9a86e7e048a0b7eada054f4dd79a56bbfa911fbdacf900ac5b567cbb7d9,
81768585 bytes. Engine unchanged:
09dab62535ac5ac89f68b6f274ae3c407af709d3f9dbc12dc4799b480e06f329.
Both source PCM/WAV identities match R4b1 Tiny trial exactly.
English: en detected, 0/20 word errors, 141493 samples, one cue,
24.619s, PCM 4e48ced3386e0ad44584b2736bb26ec84dc9df19a78137a6c48387a774f839d5.
Portuguese: es detected, 13/20 word errors (65%), 141288 samples,
two cues, 27.797s, PCM
591d4847fd4bee0832be2cc9dfbb7eaf3d5b9a11f1b7bec01b6a780424601ef1.
Tiny PT was la and 16/20 errors (80%); English 0/20. Both multilingual
profiles correctly fail automatic qualification on the current clean
synthetic fixtures. No general real-voice quality conclusion.
Base exact model preserved, isolation/cgroup/swap/no ceiling/OOM
and cleanup passed; group memory peak 445657088 bytes (~425 MiB),
10 tasks, CPU 26892474 us, wall 53.89s, service 54.536s; unit/cgroup
collected. Native language/word gate exit 1 as expected.

## Diagnostic decision and implementation

Do not download a third model or lower the quality gate. Separate
automatic-language classification from conditioned decoding and
inspect synthesis encoding. New explicit --diagnose-pt mode, one
forced Portuguese run with the unchanged original PT fixture and
selected pinned existing model (recommended tested Base Q8_0).
Same fixed paths, no translation/prompt, all existing input/output,
artifact, identity, timeout, sandbox, memory/CPU/task and cleanup
limits. It is a diagnostic, not a candidate for automatic language
qualification. The automatic command and acceptance still require
auto, and both original synthetic fixtures must pass the original
35% word error and exact language gate. Forced mode accepts only
params.language=pt and result.language=pt; requested language is
recorded in the review-required candidate. Forced output cannot pass
the automatic quality gate even when its word error is zero.
No arbitrary language string or use with user media.

Re-synthesize the same Portuguese reference with eSpeak -b 1 (explicit
UTF-8), compare exact resulting padded PCM digest/sample count with
the original synthesis. No second inference, new model, transcript
logging or private input. eSpeak option verified in upstream source:
https://github.com/espeak-ng/espeak-ng/blob/master/src/espeak-ng.c
on 2026-12-26. This comparison tests encoding effect only, not
voice accuracy or equivalence to human speech.

Report PORTUGUESE DIAGNOSTIC with reported (not detected) language,
requested pt, word errors, unchanged gate threshold as an advisory
word score, exact digests, UTF-8 equality, no production or auto
qualification. Exit zero indicates diagnostic completed and resources
collected, with explicit NOT QUALIFIED marker; does not indicate
word accuracy or automatic-language success. Structural, identity,
process or resource failures still fail closed. Compare original
diagnostic PCM with observed R4b2 digest above before drawing
conclusions. If it differs, do not directly compare accuracy.
No native execution in development; no download, merge, production
activation, real upload or broader authority.

## Development verification

Focused: 13 speech fixture and 11 transcription test methods,
all passed on Python 3.12.16 and 3.13. Mocked forced diagnostic checks
single inference, explicit UTF-8 identical and different cases,
no automatic PASS even with zero word errors and cleaned paths.
Pure parser rejects forced output through auto entry point, and
rejects automatic or inconsistent language in forced entry point.
Partial development regression: 36 unittest modules, 386 collected,
385 passed, one skipped (full app absent), 19.748s, exit zero.
Three pytest-only modules excluded: test_library_scanner_input,
test_library_scanner_snapshot, test_library_scanner_workflow
(pytest absent). Expected R7e negative-path message is not a suite
failure. Next: run explicit diagnostic on Launcher, then select
further strategy only from evidence. Roll back by reverting isolated
source/test/checkpoint changes; no schema or production state touched.
