# V1.2.6 R5b — Experimental Ollama protocol and local discovery

2026-12-26 (America/Sao_Paulo), PR #150 draft,
feature/v1.2.6-library-media, parent d6379f750dfd70e1b54281c738b9c3b0d082c076.
Base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.

## Observed Launcher
R5a library regression: 837 passed, 873 subtests passed, 43.81s.
Owner supplied ollama list. Select existing qwen3:4b-instruct for
initial text-only translation candidate (reported 2.5 GB disk,
ID prefix 0edcdef34593). This is a selection, not a quality,
memory-fit, proven digest or authorization to load the model.
No model downloads, changes to active Foundation, service start,
model load, GPU use, actual translation, upload or merge.
R4b4 speech quality remains failed; no dependence on ASR.

## Changes
- library_media_translation_ollama.py: pure bounded generate
  HTTP-wire contract for this single observed tag and digest prefix,
  full digest still required as a controller claim. Fixed system
  instruction, source as untrusted JSON data, schema with exact cue
  count, PT-BR intent, no external tools, nonstreaming request,
  think=false, keep_alive=0. Requested CPU-only (num_gpu=0), 2 threads,
  context=4096 and generation cap=512 tokens. These are API requests,
  not enforced kernel resource caps or verified provider behavior.
  Smaller experimental request ceiling: 4 cues and 3072 ASCII bytes
  of R5a payload, no truncation or partial output accepted at contract
  level. Actual tokenization/context handling remains unqualified.
  Bind the complete wire digest to the R5a exact source, glossary,
  model and engine claims. Require HTTP 200, exact tag, done=true,
  stop reason, bounded token claims, no nonempty thinking, strict
  JSON envelope/inner schema and byte caps (128 KiB envelope,
  existing R5a inner cap); reject unexpected fields, incomplete
  coverage, tool calls, altered request, malformed output.
  Optional bounded legacy context/metrics ignored as authority.
  Review-only, no production qualification. Prompt instructions are
  not a security boundary. No transport to generate endpoint.
  API shape checked against https://docs.ollama.com/api/generate
  and https://docs.ollama.com/capabilities/thinking on 2026-12-26.
- scripts/qualify_library_media_translation.py: read-only discovery,
  fixed numeric loopback ports 11434/11435, only GET /api/version
  and /api/tags, no proxy, no redirect, no credentials, bounded
  response, timeout. Report only selected candidate, full manifest
  digest claim and size, installed executable locations. Does not
  contact a remote server, start any service or load models.
  No claim of local artifact attestation from API inventory.
- Existing library_media_ experimental boundary applies; no change
  in Guardian policy or runtime routes. No real input or private
  transcript. Future actual inference requires separate isolated
  process/service, pinned manifest and blobs, no network except
  isolated loopback, independent resource limits, no active service
  mutation, cancellation and cleanup. Explicit user-approved model
  storage access needed; no large artifact copy assumed.

## Verification
9 focused unittest methods (3 new Ollama/discovery, 6 R5a) passed
on Python 3.12.16 and 3.13.5. Tests use authored bytes and mocked
metadata, not inference: wire/response binding, token claims,
incomplete/unknown response, exact model, glossary/profile changes,
review-only, allowed discovery scope and duplicate/missing identity.
Partial regression: 38 unittest modules, 395 collected, 394
passed and 1 skipped (full app absent), 19.652s, exit 0.
Three pytest-only modules excluded: test_library_scanner_input,
test_library_scanner_snapshot, test_library_scanner_workflow
(pytest absent). Expected R7e negative-path diagnostic is not a
failure. Syntax compiled. No live model or service contacted in
development. Launcher discovery and focused regression next.
Rollback: revert these isolated files; no schema or runtime changes.
