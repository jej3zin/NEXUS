# V1.2.6 R5c1 — exact V2 manifest and private named tag

2026-12-26 (America/Sao_Paulo), PR #150 draft,
feature/v1.2.6-library-media, parent 5a71e4be7191cfaee38bb6d8f791733f5443ea06.
Base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.

## Observed Launcher R5c and read-only follow-up
R5c exact manager/kernel caps passed (5 GiB, CPU 100%, swap zero,
96 tasks), failed closed before native startup because the legacy
manifest SHA-256 differed. Unit collected, exit 1, 379ms runtime,
36 MiB peak, no inference. Owner then reported exact local root
/var/lib/ollama and these identities for qwen3:4b-instruct:
- legacy manifests/registry.ollama.ai/library/qwen3/4b-instruct,
  1022 bytes, SHA-256
  6214d088d3846e16c9fe00adcbabdbfddc61ce4a70daacc46cb2310c38603054;
- manifests-v2/ollama.com/library/qwen3/4b-instruct is a relative
  symlink to ../../../../blobs/sha256-0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0;
- referenced V2 document is regular, 859 bytes, SHA-256
  0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0,
  exactly the previously observed API digest.
Owner's read-only ollama show --modelfile reported GGUF source
blob sha256-85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9.
No model replacement or invalid integrity waiver. The manifest
mismatch was caused by selecting the legacy document rather than
the observed V2 tag/document.

## Changes and preserved gates
Select only exact observed V2 named tag. Walk fixed parent dirs
through directory FDs without following symlinks. Inspect (never
follow) leaf symlink and require exact expected relative target;
capture identity before/after and recheck before/after execution.
Open content-addressed regular blob via separate fixed path and
verify expected full manifest digest; retain prior exact layer
hash/size/type/GGUF checks and bind observed model blob digest.
Accept direct Docker v2 GGUF manifest optional runner (ggml or
llamacpp) and format (gguf) metadata; no lists, arbitrary runners,
adapters or unrecognized fields. Actual document shape still
requires native confirmation. No fallback to legacy manifest
even if its bytes happen to match. In bwrap mount the exact
manifest and referenced layers via read-only FDs, recreate only
the validated private V2 relative symlink, empty legacy directory.
Verify private V2 link and manifest before server launch. Existing
model/engine pre/post integrity, cgroup caps, isolated networking,
single model, resource and cleanup/quality gates unchanged.
No downloads, no model store writes, no active host server mutation,
no new model or grants, no release or master integration. Same
limitations as R5c: host runtime dependencies not individually
pinned, FD mounts not immutable against malicious concurrent host
writers, synthetic review only, not production/ASR qualification.
Ollama V2 layout and direct manifest fields checked against
https://github.com/ollama/ollama/blob/main/manifest/paths.go and
https://github.com/ollama/ollama/blob/main/manifest/manifest.go
on 2026-12-26; installed behavior remains to be demonstrated.

## Development verification
15 focused tests passed on Python 3.12.16 and 3.13.5. Tests use
synthetic V2 manifest/blob and relative link, conflicting legacy,
exact FD binds and private tag reconstruction. Reject missing,
wrong-digest, absolute and regular-file tag, changed tag, wrong
model layer/hash/size or format/runner, symlink/FIFO blobs, and
no legacy fallback even with matching content. Native synthetic
fixture mocked only; no model loaded in development.
Partial regression: 39 unittest modules, 401 collected,
400 passed, one skipped (full app absent), 19.705s, exit zero.
Three pytest-only modules excluded because pytest absent:
test_library_scanner_input, test_library_scanner_snapshot,
test_library_scanner_workflow. Expected R7e negative-path diagnostic
is not a suite failure. Syntax compiled. Native Launcher retry next.
Rollback by reverting the isolated code/test/checkpoint; no schema
or production changes.
