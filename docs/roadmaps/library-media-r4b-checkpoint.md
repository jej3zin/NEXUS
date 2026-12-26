# V1.2.6 R4b — Native synthetic multilingual speech gate

2026-12-26 (America/Sao_Paulo), PR #150 draft,
feature/v1.2.6-library-media, parent e67c2c84f9b2e7c9ce271a1123a2a3e70dddd994;
base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.
Independent Launcher R4a: 816 tests, 803 subtests passed, 30.16s.
Python 3.12.16 and 3.14.10 both discovered /usr/bin/whisper-cli,
espeak-ng and espeak; no Whisper/faster-whisper/torch Python module.
No model inspected, engine executed or native speech qualified in R4a.
Preserve prior R1–R3 and acquisition/seeding gates; no merge, install,
download, private media, public network, production route or upload.

## Implementation and acceptance

- library_media_speech_fixture.py: read only explicit local regular
  files (no final symlink, FIFO or directory). Bound tiny model to
  128 MiB, executable to 32 MiB. Verify exact SHA-256 while copying
  to kernel-sealed memfd; verify source size/stamp during read, close
  on all paths. The explicit operator-supplied model hash must be
  independently verified, not merely calculated from an unknown file.
- qualify_library_media_speech_native.py: use already installed
  whisper-cli, espeak-ng, ffmpeg. Separate service identity, existing
  exact cgroup manager/kernel checks (768 MiB RAM, zero swap, 50% CPU,
  64 tasks, 120 s runtime, group kill, no delegation). Launch rootless
  bwrap with sealed fd transport through --ro-bind-data and read-only
  model/executable mounts, private bounded tmpfs for audio/output/scratch,
  read-only /usr and selected code, no home, sys, external interface,
  GPU device, capabilities or inherited extra descriptors. Check
  decoy, mounted artifact hashes, host model/engine after completion,
  cgroup counters, no remaining descendants and collected unit.
  Host dynamic libraries and eSpeak/FFmpeg dependencies under /usr
  are read-only within the sandbox but not individually pinned.
- Fixed authored English/Portuguese text, local eSpeak WAV then FFmpeg
  16 kHz mono PCM; actual trailing/leading silence padding. Exact
  prepared WAV, native output and derived SRT hashes. Run single CPU
  processor, two worker threads, auto language, non-full JSON; R4a
  exact parser and window bounds retained. Gate both expected language
  tokens and <=35% word edit error (case/punctuation ignored, accents
  retained). Print evidence digests/counts/wall, never raw native
  diagnostics or candidate text. Bound both streams, subprocess
  deadlines, file limits, no original alteration or model download.
- First profile candidate: multilingual ggml-tiny.bin (77.7 MB) from
  https://huggingface.co/ggerganov/whisper.cpp/blob/fb5ed9369c26eaf08392504d8446da431e0fffb9/ggml-tiny.bin
  published SHA-256 be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21
  checked 2026-12-26. No model downloaded. Do not substitute an English-only
  model; other tiny multilingual builds need independently verified digest
  and separate qualification. This is a local synthetic capability
  gate, not production permission, accuracy benchmark or semantic review.
- Nine test methods: sealed real memfd, source mutation and wrong hash,
  nonregular paths, cancellation, bounded output file, word score and
  language refusal, actual subprocess substitute stream overflow,
  timeout/failure/reaping; mocked full two-fixture orchestration and
  cleanup. Mock is not native inference.

## Development and remaining gates

Focused 9/9 passed on Python 3.12.16 and 3.13. Source compiles.
Partial development regression: 36 unittest modules, 380 collected,
379 passed, one skipped (actual app absent), 19.699s, exit zero.
Three pytest-only modules excluded (pytest absent):
test_library_scanner_input, test_library_scanner_snapshot,
test_library_scanner_workflow. Expected negative-path R7e messages
in regression do not indicate suite failure.
Development bwrap 0.12.0 synthetic sealed-fd sandbox transport attempt
failed before payload execution (loopback NETLINK_ROUTE socket
operation not permitted). Cannot attest native sandbox/executable
transport here. Whisper/eSpeak/model unavailable in development;
actual Launcher qualification remains pending. No fallback outside
sandbox. Full library pytest and exact-model test on Launcher pending.
R4b fixture has no live Guardian grant/cancellation integration; only
standalone explicitly invoked acceptance, tested cancellation primitive,
fixed cgroup deadline/cleanup. Future production worker requires
Guardian, durable job binding, cancellation/revocation and recovery
along with exact source-media provenance, dependency qualification,
quality review and resource limits. GPU is deliberately unavailable.
Physical R2 sidecar ext4 gate, R5 translation, R6 checkpoints, R7/R8
full integration remain pending. Revert isolated added files to roll
back; no DB migration or production changes.
