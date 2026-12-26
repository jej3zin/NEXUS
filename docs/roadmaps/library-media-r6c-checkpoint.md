# V1.2.6 R6c — Native synthetic translation queue qualification

## Previous independent evidence
R6b Launcher: 860 passed, 915 subtests, 28.41s, exact head
d9b1b6dfe0c2a550b532b6db35f30350edb9e67a. R5c1 model identity,
two-cue native translation, resource and cleanup evidence preserved.
Portuguese ASR remains unqualified.

## Implementation and intended Launcher gate
Extend the existing isolated native qualification script with
explicit --queue-fixture; legacy two-cue path remains the default.
Five authored synthetic cues, deterministic exact 4+1 batches,
same fixed glossary and exact Qwen3 4B Instruct V2 artifact bundle.
Each batch uses a fresh isolated Ollama/bubblewrap process within
the existing exact systemd/cgroup caps (5 GiB, 100% CPU, zero swap,
96 tasks, 300s whole qualification; <=180s per batch). No shared
host server, GPU, external network, new model, download or broader
runtime grants. Host supervisor alone owns the private temporary
SQLite and Guardian. Sandbox reconstructs fixed batch locally;
bounded ASCII pipe sends the HTTP request-sent marker and then
validated status/wire/envelope only. Host checks exact wire, strict
frame size/shape, process exit, resource gates and empty cgroup
before normal checkpoint. Raw envelopes are not terminal logs.

Commit first real batch, revoke by Guardian STOP after second
request is sent, forcibly stop/reap bwrap and verify group cleanup.
The send marker is evidence of request transmission, not proof
the model has begun inference. Reopen DB, require exactly first
unchanged receipt and no complete review; resume only missing
batch with fresh isolated instance. Exact 5 cue sync, original
bytes and SHA, envelope/wire/plan identities, audited STOP/resume,
literal review gates; print synthetic review only. No semantic
certification, sidecar publication, physical ext4 or crash/power-loss
qualification in R6c. Existing artifact pre/post verification and
collection checks retained, including resource observations after
ordinary queue failure. Systemd is last-resort kill boundary. Native
runtime/cgroup behavior remains to be confirmed on Launcher;
real private media, production authority, public routes and master
integration remain disabled. R6a/R6b persistent lease contract
unchanged; only temporary synthetic database used, removed on exit.

## Development verification
34 translation unittest methods on Python 3.12.16 and 3.13.5
(includes 5 new qualification tests). Synthetic real subprocess
pipe, malformed/oversized response, cancellation after marker,
actual sleeping child killed and reaped by supervisor with mocked
cgroup boundary, exact batch wire identity, mocked native outputs
with real Guardian and SQLite close/reopen and exact two receipts.
Full prior R5c tests retained. No actual Ollama inference or native
bubblewrap/cgroup test in cloud development.
Partial regression: 42 modules, 420 collected, 419 passed, one
skipped (full app absent), 19.810s; same 3 pytest-only scanner
modules excluded. Expected R7e negative-path diagnostic not a
failure. Focused suite rerun after additional exact receipt/audit
checks. Launcher full library regression and --queue-fixture
native qualification pending. Rollback by reverting the script,
new tests and this checkpoint; no production database migration.
