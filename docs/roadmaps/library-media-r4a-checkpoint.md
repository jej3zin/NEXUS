# V1.2.6 R4a — Offline speech candidate contract

2026-12-26 (America/Sao_Paulo), PR #150 draft, branch
feature/v1.2.6-library-media, parent 8a6acd29ed6f61e3c48a0f9bc70bea0228742356.
Base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.
R3 independent Launcher report: 807 tests and 767 subtests passed
in 30.50s; FFmpeg/FFprobe n9.1. Real synthetic media qualification
passed in user systemd cgroup (768 MiB memory, swap zero, CPU 50%,
64 tasks); separate net namespace, loopback only, private fs, no
capabilities; 32000 samples and two exact cues, originals preserved.
Group peak 53760000 bytes, 12 tasks, job CPU 713869 us. Service
runtime 2.124s; no OOM, residual process or unit. Physical R2
sidecar storage acceptance remains pending. No production activation,
installation, real upload, private media or master merge authorized.

## Changes

- library_media_transcription.py: pure 16 kHz signed-16-bit LE mono
  PCM window (max 30 seconds), exact SHA-256 check, deterministic WAV
  wrapping, reject empty/odd/oversize and exact digital silence.
  Nonzero input does not prove speech.
- Candidate Whisper.cpp command profile: multilingual tiny/base
  model claim, <=512 MiB model-file size claim, 1–4 CPU threads, no
  GPU, one processor, automatic language, no translation, fixed
  sandbox paths and non-full JSON output. No native execution in
  R4a. File size is not a memory estimate and is not proof of fit.
  CLI output shape checked against upstream
  https://github.com/ggml-org/whisper.cpp/blob/master/examples/cli/cli.cpp
  and CLI README on 2026-12-26; not yet verified against installed
  Launcher version.
- Untrusted native output: strict UTF-8 JSON, duplicate keys rejected,
  128 KiB cap, 256-segment cap, exact restricted metadata/parameters,
  model multilingual/type claims, language token claim, timestamp
  strings agree with millisecond offsets, 10 ms resolution, positive
  nonoverlapping intervals within real PCM sample count, bounded plain
  text via existing SRT contract. Process exit must be zero. Empty
  transcript is inconclusive. Exact input/wav/raw-output/SRT digests,
  declared artifact identities and profile retained in candidate.
  No semantic claim, provenance verification, authority, persistence,
  publication or production qualification. Review always required.
- qualify_library_media_speech.py: read-only executable/import-spec
  discovery; does not execute native binaries, import candidate ML
  modules, inspect model files, download or install anything.
- test_library_media_transcription.py: nine test methods using only
  synthetic bytes and authored text, not real inference. Tests include
  exact WAV/SRT and digests, output/schema/timing/identity refusals,
  malformed JSON/UTF-8, silence, review and explicit nonqualification.

## Validation

Focused unittest: 9/9 passed on Python 3.12.16 and 3.13.
Partial development regression: 35 unittest modules, 371 collected,
370 passed, 1 skipped (full app absent), 19.394 s, exit zero.
Excluded exact pytest-only modules: test_library_scanner_input,
test_library_scanner_snapshot, test_library_scanner_workflow
(pytest absent in partial workspace). Expected negative-path R7e
diagnostics in regression do not indicate suite failure.
Development discovery: no whisper-cli, whisper, whisper-cpp, espeak-ng,
espeak, piper or whisper/faster_whisper/torch Python specs. No real
speech model was loaded. Launcher full pytest and diagnostic pending.

## Next

R4b: identify actual installed engine and versions, operator-approved
local model with exact digest/provenance, multilingual support and
small candidate size. No automatic download. Generate only synthetic
spoken fixtures; measure accuracy/language/timing, CPU/RAM then GPU
separately if authorized, physical isolation and actual cgroup limits,
timeouts, cancellation, worker cleanup, no external network. Verify
exact bytes of model and executable/dependencies before execution and
bind evidence to the same worker/run. R4a parsing cannot establish
that relationship: artifact identities and process status supplied to
it are claims, not attestations. Maintain Guardian-independent gate
and no runtime routes. Unknown native schemas or unqualified profiles
remain disabled. Rollback: omit/revert isolated R4a addition; no schema
migration or production state touched.
