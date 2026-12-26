# V1.2.6 R5a — Bounded subtitle translation candidate, independent of ASR

2026-12-26 (America/Sao_Paulo), PR #150 draft,
feature/v1.2.6-library-media, parent 4733ea8730d04cc08c0ecf5bb11afcb4ec6eedb3.
Base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.

## Observed Launcher R4b4 (FAILED quality gate)
Base Q8_0 c577b9a86e7e048a0b7eada054f4dd79a56bbfa911fbdacf900ac5b567cbb7d9,
81768585 bytes, engine
09dab62535ac5ac89f68b6f274ae3c407af709d3f9dbc12dc4799b480e06f329.
Explicit pt, both reported pt (not auto detection).
- Original: 4/20 word errors (20%, pass), 141288 samples, 2 cues,
  15.132s, PCM 591d4847fd4bee0832be2cc9dfbb7eaf3d5b9a11f1b7bec01b6a780424601ef1,
  same exact PCM, WAV, native JSON and SRT digests as R4b3.
- Distinct: 9/20 word errors (45%, fail), 171466 samples, 3 cues,
  17.589s, PCM 5bd4f5dc5327ef8d058c8f0fb8ffd067ea03953789cd69e780c96b0b3b359da6,
  WAV ea21ffd03b2ece53f7d6cd91e89cf84eae394871e2217af6f6968f412036aa10,
  native JSON 82910e5fd91bf1dd72c1c6a49f61d06860a0279fa003b2d041346116321f32b2,
  subtitle 5f0d3c9d244cf83f98b686decf8b8adeb49c2dd412fc46abd6537f6cf18257d7.
The per-fixture 35% threshold was correctly enforced, exit 1.
Group peak 446164992 bytes (~425.4 MiB), CPU 16971663 us, 10 tasks,
swap 0, wall 34.085s, service runtime 34.629s. Exact isolation,
resource management, artifact preservation, no OOM/ceiling events
and service/cgroup collection passed. Both automatic and known-PT
speech qualification remain failed, no production permission.
Do not lower the gate, discard the second sample, enlarge the
profile or download another model automatically. Defer speech
qualification; advance R5 in the already approved roadmap using
existing, eligible subtitles rather than unqualified ASR. This is
a development sequencing decision, not authorization to ship ASR.
Synthetic TTS results are not evidence about real human voices.

## Implementation
New library_media_translation.py is a pure standard-library contract:
- Bounded complete SRT input (16 KiB, 24 cues), validated by existing
  strict SRT parser, explicit source-language claim, PT-BR target.
  No general document chunking or long-file support yet.
- At most 32 glossary terms of 64 characters each, plain text only,
  unambiguous case-folded source terms. Request binds exact source
  bytes, cue identities, original context, timestamps, glossary
  digest, policy identifier and expected engine/model SHA-256 claims.
  Deterministic ASCII JSON transport payload capped at 32 KiB.
- Output capped at 32 KiB. Strict UTF-8 JSON, unique keys, exact
  shape and ordered complete integer cue IDs; no output commands,
  paths, settings, timing edits, unknown fields or partial coverage.
  Reject nonzero exit, changed request/source/model/glossary and
  malformed text. Derive through existing SRT contract, original
  time boundaries unchanged. Bind raw response and derivative hash.
- Return review-only candidate with original and proposed cue text,
  existing readability flags and literal glossary-review flag.
  Missing exact glossary term is advisory (not semantic accuracy).
  All candidates require review, even if no flag was raised.
  Text and payload hidden from repr; no logging or disk I/O.
  Request is data, not a trust boundary against prompt injection.
  No model execution, actual translation quality, language
  detection, model artifact attestation, persistence, Guardian
  authorization, publication, runtime route, real data or network.
  Existing experimental library_media_ boundary covers the module.
  Actual runner must bind verified artifacts, exact inputs/output,
  no tools/network, admission/caps/cancellation/cleanup, and human
  review before any separate guarded publication. No new grant.

## Development verification
25 focused methods (6 new translation, existing subtitles and
sidecar store) passed on Python 3.12.16 and 3.13.5. Tests cover
deterministic digests/context, original timings, review flags,
privacy repr, tampered inputs, changed glossary/profile, strict
output schema, malformed/oversized/deep output, coverage, invalid
types, limits, nonzero exit and instruction-like source text as
data. Partial regression: 37 unittest modules, 392 collected,
391 passed, 1 skipped (full application absent), 19.722s, exit 0.
Three pytest-only modules excluded in this environment:
test_library_scanner_input, test_library_scanner_snapshot and
test_library_scanner_workflow (pytest absent).
Expected R7e negative-path diagnostic is not a suite failure.
Launcher full library pytest next. Then select already-installed
offline text model/runner evidence and qualify with authored
subtitle fixtures, no network, no new download without approval.
Physical sidecar publication and actual model output remain
unqualified. Rollback by reverting these three isolated files;
no migration, activation, master merge, release or upload.
