# V1.2.6 R4b2 — Explicit pinned multilingual Base Q8_0 candidate

2026-12-26 (America/Sao_Paulo), PR #150 draft,
feature/v1.2.6-library-media, parent 9a60f900c4f64200276b55a3877211504ddb0301.
Base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.

Launcher R4b1 actual evidence: engine SHA-256
09dab62535ac5ac89f68b6f274ae3c407af709d3f9dbc12dc4799b480e06f329,
tiny model 77691713 bytes,
be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21.
EN: language en, 0/20 word errors, 141493 samples, one cue, 13.586s;
PCM SHA-256 4e48ced3386e0ad44584b2736bb26ec84dc9df19a78137a6c48387a774f839d5.
PT: language la (Latin), 16/20 word errors, 141288 samples, one cue,
24.708s; PCM SHA-256
591d4847fd4bee0832be2cc9dfbb7eaf3d5b9a11f1b7bec01b6a780424601ef1.
Language/word gate correctly denied whole qualification (exit 1).
The source of the PT error is not proven solely by these two phrases;
the single Tiny+synthetic fixture profile is not qualified for both
languages. Exact host model preserved; no ceiling/OOM or descendants;
systemd unit and cgroup collected. Group memory peak 391163904 bytes
(about 373 MiB), swap zero, tasks peak 10, CPU 19655853 us, wall
39.517s; service runtime 40.120s. Isolation and resource cleanup
demonstrated for this fixture even though quality failed.

## Candidate and changes

Select official multilingual Base Q8_0 as a single next candidate
rather than loosen quality or repeatedly retry the Tiny model.
The upstream Git LFS pointer at exact revision
0b364b566045a405be7225ee1e415a073e04da77 provides:
https://huggingface.co/ggerganov/whisper.cpp/raw/0b364b566045a405be7225ee1e415a073e04da77/ggml-base-q8_0.bin
SHA-256 c577b9a86e7e048a0b7eada054f4dd79a56bbfa911fbdacf900ac5b567cbb7d9,
size 81768585 bytes (~81.8 MB decimal, 78 MiB).
Checked 2026-12-26. File size is not peak RAM or speed; no
claim of superior measured quality or resource fit. No download in
development, original Tiny retained. Owner must separately authorize
the local Base download via prompt; no auto-download or auto-fallback.

- Explicit --model-profile tiny (default for compatibility) or
  base-q8_0. Both actual official artifact digests and byte counts
  allowlisted; no cross-binding, arbitrary file or implicit fallback.
  Reject mismatch before launch, revalidate inside dedicated service
  and worker, exact-size cap on sealed input. Base model metadata
  must report base, multilingual, while model SHA/size are fixed.
  Selected profile forwarded explicitly and included in each report.
- Keep precisely the same authored English/Portuguese text, TTS
  voices/speed, PCM padding and parser, auto language, CPU two
  threads/one processor, cgroup 768MiB/zero swap/50% CPU/64 tasks,
  native deadlines, cleanup, and <=35% word errors with correct
  language. No GPU or real media. Same source PCM fingerprints
  expected on unchanged local synthesis environment; compare logs
  rather than assume. R4a candidate parser remains unchanged.
- Tests: exact model cross-binding/size refusal, sandbox argument
  transport, native JSON Base metadata accepted only for explicit
  Base type, fixed command unchanged, existing Tiny path retained.

## Validation and next step

Focused: speech fixture 13 tests and transcription 10 tests, all
passed on Python 3.12.16 and 3.13. Syntax compiles. Partial development
regression: 36 unittest modules, 385 collected, 384 passed, one skipped
(actual app absent), 19.783s, exit zero. Three pytest-only modules excluded
(pytest absent): test_library_scanner_input, test_library_scanner_snapshot,
test_library_scanner_workflow. Expected R7e negative-path message was not
a suite failure. No native Base inference in development. Need Launcher run with exact approved
digest and same gates. If Base fails, inspect actual evidence and
synthetic voice/language behavior before further model downloads;
do not promote Tiny or Base to production or hide failed PT result.
No master merge, production activation, external media or upload.
Rollback isolated source/test/checkpoint change; no migration.
