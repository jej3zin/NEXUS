# V1.2.6 R4b1 — Preserve failed language evidence and verify cleanup

2026-12-26 (America/Sao_Paulo), PR #150 draft,
feature/v1.2.6-library-media, parent d4a6f8d87d6f2a5d4584429a9b64703f936c0ec6.
Base master 34b2cfd4b620e77319e909ac821961e8421cc6ef.

Launcher R4b regression: 825 tests, 820 subtests passed in 28.77s.
Operator explicitly authorized the one-time download of the official
multilingual tiny model. Source/download SHA-256 verified:
be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21.
No second download required. The model is separate from the installed
NEXUS. Actual service passed exact manager/kernel caps (768MiB,
zero swap, CPU 50%, 64 tasks), separate network namespace, loopback
only, private paths, no GPU/capabilities, pinned read-only artifacts.
Native parser accepted at least one result, which failed expected
language check. Service exit 1; runtime 38.662s, CPU 19.257s,
systemd memory peak 383.6M and no swap. The previous quality check
raised before reporting which fixture or which language was claimed;
cannot infer either from the stack trace. Do not count this as native
language/ASR qualification. Previous outer exception also skipped
explicit collection and post-run model/group checks. No claim of
verified cleanup for that original failure.

## Change

Keep the exact same two authored fixtures, voices, engine/profile,
window, immutable artifact checks, output budgets, sandbox and resource
caps, expected languages en/pt and 35% word-error gate. No threshold
or model changes. Structurally valid native output obtains an
independent word edit score even if language is wrong. Record expected
and detected language, exact word errors/reference word count, both
gate results, input/WAV/native JSON/SRT digests and timing, after
identity checks and fixture cleanup. Do not emit raw text/diagnostics.
Continue to the second bounded synthetic trial following a quality
disagreement only. Structural, cancellation, identity or runtime
failure still aborts immediately. Both valid fixtures must pass;
failure remains nonzero and no overall PASS printed. No publication
or production authorization.

On ordinary completed child failure, service checks host decoy,
artifact identity, singleton cgroup and metrics before propagating
nonzero status. Outer launcher checks exact unit/cgroup collection
before propagating ordinary nonzero systemd-run completion. On a
launcher timeout or other exceptional failure, no success is claimed.

## Validation and next step

Focused 11/11 passed on Python 3.12.16 and 3.13. Mocked full pipeline
now proves wrong language with perfect words and right language with
wrong words both fail, both reports emitted after cleanup, no false
PASS. Exact 35% boundary and failure collection tests. Partial
development regression: 36 unittest modules, 382 collected, 381 passed,
one skipped (actual app absent), 19.601s, exit zero. Three pytest-only
modules excluded (pytest absent): test_library_scanner_input,
test_library_scanner_snapshot, test_library_scanner_workflow. Expected
negative-path R7e diagnostic does not indicate suite failure. These are
not native ASR quality tests. Reuse same local hash-verified model on
Launcher. Assess actual per-fixture evidence before changing a model,
voice or test set; no automatic retries or profile downgrade.
Native ASR remains unqualified. No new download, merge, real upload
or production activation. Revert the three changed source/test files
plus this checkpoint if necessary.
