# V1.2.6 R5c — isolated native synthetic Ollama translation

2026-12-26 (America/Sao_Paulo), PR #150 draft,
feature/v1.2.6-library-media, parent 440cafc0d1a197901494c58b7530850a6984d16e.
Base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.

## Launcher R5b observed
9 tests and 63 subtests passed, 0.19s. Read-only discovery found
qwen3:4b-instruct, version 0.40.25, port 11434, model size claim
2497293803 bytes, manifest identity claim
0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0.
Port 11435 not confirmed. /usr/bin/ollama and /usr/bin/bwrap
present; llama-cli absent. No inference or artifact verification
performed in R5b. R4 speech qualification still failed.

## New experimental gate
- Exact known manifest SHA-256 required, strict bounded Docker v2
  manifest, config, exactly one GGUF text model, accepted metadata
  layer kinds only, 12-layer cap, total <=3 GiB. Read only the exact
  manifest and referenced blobs under explicit canonical owner-selected
  model root. Open fixed descendants through directory FDs, refuse
  symlinks, nonregular files and inconsistent size/identity. Verify
  exact blob hashes and GGUF magic, hold descriptors, rehash all after
  worker exit and confirm identity stamps. Pin installed engine FD
  and observe SHA-256 before and after. No downloaded/copied large
  model, no file deletion or changes to Ollama's active store.
  Read-only FD binds, not immutable copies against malicious
  concurrent host writers; pre/post checks cannot prove immutability
  during use. Host runtime /usr/bin and /usr/lib read-only; dynamic
  dependencies not individually pinned. Never use as production
  attestation. Model root outside mounted driver/runtime directories.
- New dedicated regular-user systemd service: 5 GiB memory, zero
  swap, 100% CPU quota (one logical CPU), 96 tasks, runtime <=300s,
  stop <=5s, control-group kill, no new privileges, no delegation.
  These are separate text-model experimental limits, not relaxed
  caps of media/scanner/speech. Launcher preflight requires at least
  6 GiB MemAvailable, no existing qualification unit, no sudo.
  Owner explicitly chooses whether to run this larger profile.
  Check manager invocation identity and kernel cgroup caps, no
  ceiling/OOM events, group peak/CPU/task/swap metrics, singleton
  after worker and unit/cgroup collected even after nonzero service.
- Bubblewrap FD-bound model files/engine, separate PID and net
  namespaces, loopback only, no capabilities, private HOME/tmp,
  no host user directories/GPU devices, no inherited application FDs.
  Run new /usr/bin/ollama serve only inside sandbox. No request to
  active host server. No cloud, no prune, one model/one parallel
  request, CPU requested. Private GET version/tags must confirm
  exact installed version and one exact model. Single fixed
  synthetic two-cue English SRT with glossary; no user media.
  POST only exact bounded R5b generate body. Reuse strict candidate
  acceptance, timing and source identities, record exact output
  hashes, token/latency claims, literal glossary/unchanged text
  checks. Display only authored synthetic cue text and candidate
  text, require human semantic review regardless of flags. Explicit
  PASS is structure and resource gate, not semantic or production
  qualification. No Guardian grant, runtime route, changes to
  active services, uploads, release or master merge.
- Reference API options/environment and manifest layer types checked
  against Ollama official docs/source and bubblewrap --ro-bind-fd
  release/source on 2026-12-26; actual installed binary behavior
  remains to be qualified. Known model store may be unreadable by
  normal user or differ from strict expected format. Fail closed;
  no root access, permission edits or fallback.

## Development verification
14 focused unittest methods passed on Python 3.12.16 and 3.13.5
(5 new artifact/native orchestration methods, 9 R5 contracts).
Synthetic bundle tests hash and identity, descriptor cleanup,
manifest schema, wrong digest, symlink/FIFO, modified blobs, FD
mount command, disallowed HTTP endpoints, mocked native success
and failed-response cleanup. No actual Ollama or real model loaded
in development. Launcher native gate pending; no quality claim.
Partial regression: 39 unittest modules, 400 collected, 399
passed, one skipped (full app absent), 19.736s, exit zero.
Three pytest-only modules excluded: test_library_scanner_input,
test_library_scanner_snapshot, test_library_scanner_workflow
(pytest absent). Expected R7e negative-path diagnostic is not a
suite failure. Syntax compiled. Rollback: revert isolated code,
tests and checkpoint; no DB/schema, production or release change.
