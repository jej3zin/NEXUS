# NEXUS v1.2.6 — Languages and multimedia / R1
Owner authorized 2026-12-26 after v1.2.5 merge and physical ext4
acquisition/quarantine R7d/R7e PASS. Base:
34b2cfd4b620e77319e909ac821961e8421cc6ef. Branch:
feature/v1.2.6-library-media. Previous experimental feature remains
dormant; real uploads, production grants, public network and release
are not authorized.

## Scope and order
Derived from LIB-01/02/03/07/08/09/10/13/15/19 and the languages flow
in docs/NEXUS_LIBRARY_MASTER_SPEC.md. Reuse existing volume identity,
catalog, hash, quarantine isolation, worker admission, Guardian and
evidence patterns. No model dependency or new frontend/runtime route
at R1. Workspace inventory and repository search did not identify an
existing library subtitle module; search is incomplete, not a proof
of absence of all media functionality.

- R1: bounded pure SRT contract and PT-BR derivative proposal,
  exact cue identities/timestamps and original/derivative digests;
  explicit language claim only, no language detection or translation
  engine claim. Boundary regression (no runtime import or endpoint).
- R2: guarded pinned original and sidecar derivative store with
  exact hash, volume, independent source eligibility, atomic publication,
  versioned provenance, cancellation, no original modification.
- R3: isolated FFprobe/FFmpeg capability and synthetic subtitle/audio
  extraction, strict parser bounds, offline and resource caps. No
  installation or new format enabled without independent qualification.
- R4: offline language identification and transcription adapter;
  small local model qualification, no auto-download, CPU/4GB VRAM
  measured before choosing defaults.
- R5: offline translation adapter, glossary/provenance and explicit
  quality review with original context; model output is untrusted data.
- R6: persistent progress, crash/revocation, resumable processing,
  resource profiles and queue guards.
- R7: synthetic original-to-PT-BR independent Launcher qualification,
  original unchanged, sync review, real engine and resource evidence,
  physical ext4 and full regression before frozen candidate.
- R8: CI, audit, user-authorized integration and post-merge check.
  ASS and MKV derivative/dubbing remain separate qualification scope;
  no public distribution or playback activation.

## R1 implementation
Python standard library only, pure byte input/output, no file paths,
filesystem, subprocess, network, models, DB, or credentials. Strict
UTF-8/BOM and LF/CRLF SRT subset; sequential cue ids, canonical timing
syntax, positive nonoverlapping intervals within 24h, max 120 seconds
per cue. Bound input/output to 2 MiB, max 10000 cues, max 512
characters and four nonempty lines per cue. Unsupported layout,
encoding, formatting/markup/controls, empty, missing, duplicate or
reordered cue fails closed. Intentional restrictions: real overlapping
subtitles, markup and some script formatting require separate support;
no silent repair. Exact original bytes are not regenerated or modified.
Canonical output is separate UTF-8 bytes; hash input and output.
Translation proposals require exact ordered cue coverage; original
timings unchanged. Caller-supplied language claim is not detection
and PT-BR target is an intent, not proof of language or correctness.
Advisory flags for >42 characters/line, >20 characters/sec, unchanged
text; review is always required, even with zero flags. These are
initial review heuristics, not universal readability standards.
No user-facing rendering, semantic fidelity, translation quality,
source-media identity, parser sandbox, persistence or production
authority claimed. No logging of subtitle text; dataclass repr omits
cue/proposal text and derivative content. Real assets not used.
Added library_media_ to dormant library route/import boundary;
test both named routes and disguised endpoint modules.

## Verification and handoff
R1 focused: eight unittest methods on Python 3.12.16 and 3.13,
including exact SHA/timing roundtrip, malformed inputs, omitted/reordered
proposal, byte/cue limits, invalid encodings and review heuristics.
Initial broad discovery: three import errors for pytest-only modules
because pytest is absent. Rerun excluding exactly those three modules:
32 unittest modules, 345 collected, 344 passed/1 skipped (16.687 s).
Skip due to the partial checkout lacking the actual Foundation app.
Focused tests rerun after repr privacy hardening; syntax compiled.
No native engine, GPU, private source, or physical disk writes tested.
Launcher full library pytest and CI remain pending.
