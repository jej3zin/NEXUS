# Developer R2a — supervised recovery from empty proposal

2026-12-27 BRT. PR #153, branch feature/developer-autonomy-r2-functional-cycle,
parent ccf0708759307958ef85922c587b8d72f66b97b9. Same owner-approved local
Developer qualification, no merge/activation or change to Guardian policy.

## Launcher R2 observed (owner log)

Four pytest cases passed, one failed, 16.51s. Native offline/read-only
sandbox control passed. Baseline native test receipt: commit
2cd4eb18e344e386fe154e42eed3a6d64cc4dcfa, run
ba0cf449-bdf8-48c7-a95d-da9071e864ff, log SHA-256
d060da4062f11dcc289d7e7a970ef16afa5f021a79a0d30aa25bd578bf9655b5,
1/5 passed, exit 1. Exact local model qwen2.5-coder:3b produced
a 12-byte empty edit envelope in 3164.02 ms (SHA-256
d4455a0831bada2fd4f8c650736d210e98ce297b08225a642ac000e3dfa4b649).
Exact validation correctly rejected it; no patch/functional candidate
was accepted. Reason for the model's decision cannot be established.
R2 not homologated. R1 and native baseline evidence remain valid.

## R2a changes

Distinguish valid empty edit list from malformed or excessive edits;
classify it as no_edits in existing rejection/retry vocabulary.
It is still rejected by exact validation. Existing default API and
inference continue to reject, not auto-retry. Only opt-in synthetic
cycle uses at most one fresh human-confirmed retry, with new goal
digest bound to the exact rejection observation; eligible reason must
be no_edits. The retry has the existing admission/lease, policy, exact
snapshot/model checks and timeout. Final model identity/revision/profile
and source receipt must match first observation; repeated empty answer,
other errors, denied consent or revocation fail closed. No automatic
authority to write or run; original exact synthetic oracle still
required, followed by explicit separate patch/review/test approvals.

## Development and next gate

Three files compile with Python 3.12.16. Extracted real parser and
reason mapping exercised six cases, including malformed and excessive
lists, duplicate keys; only exact empty list eligible. Extracted bounded
retry helper exercised all six modes using fake proposals: recovery,
decline, repeated empty, other rejection, changed identity, revocation.
Full pytest/native runtime and inference not available here. Launcher
must run focused cognition/sandbox regressions and the R2a functional
cycle. If retry fails, retain failure rather than weaken acceptance
or switch model silently. No production runtime retry loop introduced.
