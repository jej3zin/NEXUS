# NEXUS V1.2.8 R7a — Dedicated test supervisor and Launcher regression gate

2026-12-26 (America/Sao_Paulo). PR #152, draft,
branch `feature/v1.2.8-library-semantic`,
parent `c4cd91052319e998bab32b2093daf2485be2c45e`.

## Independently observed Launcher results (owner log)

Both R7 read-only system-fixture evidence audits passed, with exact digests
`16e033dd0862f9fbab2da6c2eb2bf7a7816caf4d753143f7730a1d5403e1aa71`
and `fa32a604d23695432ae4ac04c77b0359b313bcc0ba24dd2a4fc03a608d5edd52`.
Verified two source jobs, five checkpoints, two separated plans, exact
request chains, original stamps, SQLite integrity, Guardian audit and
released leases for each. No independent recomputation of vector scores.

Full backend pytest failed: 4046 passed, 2 failed, 34 skipped,
1231 subtests passed, 2 warnings, 331.17s. Both failures occurred at the
same dedicated subreaper admission guard, in the independent audit and
classified-source crash tests. The full runner already owned children;
the log cannot identify which earlier tests/processes created them.
The existing guard correctly refused to become a subreaper in this context.

## Correction scope

Only two test files and this checkpoint. Execute each real crash case
in a fresh Python interpreter with an explicit unittest case and 90-second
timeout; the outer test asserts exit status and includes failure output.
Keep all original pidfd, actual SIGKILL, child collection, ledger and
fresh-grant checks in the dedicated process. The source crash test now
also holds an unrelated parent-owned child alive, checks that it survived,
and closes its stdin to exit normally. No mocking/skipping the subreaper
guard, no production or qualification script changes. The guard remains
fail-closed. No need to regenerate already-audited evidence.

## Development validation

Python 3.12.16 in partial development workspace; no pytest installed.
Semantic unittest discovery: 72 passed in 1.402s. Same 72 tests with an
additional live child owned by the suite runner: 72 passed in 2.245s,
unrelated child preserved. Broad library unittest regression with live
unrelated child: 560 cases, 559 passed, one full-checkout skip, 24.163s;
three pytest-dependent scanner modules excluded. Outer child exited
normally. Native inference/cgroups not rerun; fixture substitutes only
the same components as before. Full backend gate remains on Launcher.

## Next gate / approved priority

Full backend regression at exact final revision, isolated HOME/XDG.
The earlier two audits remain accepted because their code and evidence
are unchanged. External HDD qualification stays deferred, not waived.
No merge or production activation authorized by this checkpoint.

Owner approved prioritizing local autonomous development next. After
the current failed gate has been corrected and independently passed,
reconcile existing Developer/editor/Local CI and Mission against
PQD-001 and the current Launcher/main changes, before proposing a
minimal integrated acceptance fixture. Reuse existing policy, task
state, Git workspaces, validation and recovery; no new overlapping
engine, no unrestricted code execution, no autoapproval. The initial
target is one isolated synthetic project task from bounded requirement
through test failure, diagnosis, correction, revalidation, checkpoint
and human-reviewed evidence. Scope is a proposed qualification target,
not a claim of current runtime capability. No new version or release
promotion is implied.
