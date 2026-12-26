# R7b — Correct native descendant exit gate before quarantine publication

NEXUS v1.2.4, draft PR #148, feature/v1.2.4-content-acquisition.
Parent c60944638c56f087fb759638ffa4508491e1c1ea;
master base 331347293c9147066108b70838e019173376b2c3.
25 Dec 2026, America/Sao_Paulo. R7a Launcher partial receipt recorded.

## Diagnosis and correction

R7a native SIGKILL phase and durable 32768-byte checkpoint passed. After
resume and quarantine checks, the final condition erroneously interpreted
a nonempty map of already reaped descendants as residual processes.
The specific RuntimeError (rather than TimeoutError) establishes that
wait4 returned ECHILD after reaping at least one descendant. Exact statuses
were not recorded by R7a. The failure is not ignored or relabelled PASS.

- In the trusted qualification resume callback, after the main sandbox
  command succeeds, its exact report and wire output are verified and
  transport workers joined, verify the source's exact missing-piece ledger
  and require wait4 ECHILD within a five-second deadline. No cleanup signal
  is sent to reach this success condition. The nonempty map of terminal
  wait statuses is valid evidence of reaping, not liveness; print the
  count and decoded terminal codes (negative values denote signals).
  Nonzero helper statuses are diagnostic, explicitly not a statement of
  helper health. The main sandbox command must still succeed, all
  bytes/reports/decoys are still verified; no surviving process is allowed.
- Move the descendant exit gate before the trusted callback returns the
  complete output to native job persistence and handoff. Recheck cancellation
  after waiting. A still-live helper times out: retain the old 32768-byte
  checkpoint, no complete publication or quarantine receipt. Explicit
  failure cleanup remains separate and does not change a failure to success.
- At normal supervisor exit and after handoff, check ECHILD separately;
  do not silently kill a residual child on the success path. Crash phase
  still requires captured controller SIGKILL, exact native pidfd exit, no
  descendants. Bound reaping even if terminal statuses keep arriving.
- No production runtime, API, permissions, network, schema or release
  changes. Only qualification fixture and its tests/docs changed. New
  private test directories use nexus-r7b prefix; R7a evidence untouched.

## Development evidence

Three new dedicated-subprocess cases, six crash fixture cases total:
(1) real adopted helper exits normally, reaped-status map contains [0],
exit gate passes before quarantine receipt; (2) adopted helper terminates
by signal, reports [-15] and no helper-health assertion, liveness gate
passes only after ECHILD; (3) live adopted helper exceeds the bounded gate,
failure cleanup, old prefix exact, active revision 4, no quarantine
receipt, leases released. The existing negative controls and actual
process death with synthetic protocol child remain intact. Actual kernel
pidfd, wait4, signals, SQLite, sockets and leases exercised; motor and
volume discovery substituted. The slow-child test shortens the exit gate
only in test code and uses a finite synthetic child lifetime.

Python 3.12.16 and 3.13.5 targeted library unittest regression: 241 cases
each (23 modules, three new cases); focused six-case suite repeated three
times after final edits. Compiled changed files. Three pytest-only modules
excluded as before. Full Launcher pytest, actual libtorrent/bwrap R7b and
physical ext4 remain pending. This is not public-network or production
resource assurance.

## Launcher acceptance

Fetch exact R7b, run full library pytest and repeat the R7a operator-created
loopback-only namespace invocation of qualify_library_torrent_crash.py.
Expected R7b NATIVE CRASH FIXTURE PASS or R7b NATIVE CRASH PHYSICAL EXT4 PASS.
Observe explicit normal-resume descendant count and terminal codes before
quarantine receipt, 32768 verified bytes and 32768 missing bytes, SHA-256
ae5e9e2129fa62ddee77be3e0315a1c4a14e468804831b71820b17fa628de16d, measured
wall/CPU/individual RSS. Preserve any failure evidence. Explicit --data-dir
only on owner-selected approved writable non-root ext4 volume; otherwise
--fixture-filesystem is a deliberate admission substitution.

Remaining: actual native corrected acceptance and physical ext4, scanner
handoff and release-boundary integration, resource budgets and production
policy/transport. No merge or deploy; R8 independent acceptance and owner
authorization required.

## Launcher receipt — 2026-12-26

Operator reported exact SHA ed54a8924e5ce317807db59ed938227b7fc76072:
686 passed, 345 subtests passed in 15.18s. Controller SIGKILL and native
pidfd exit in 0.020s with no remaining descendants. Reopened databases:
32768 verified bytes, no receipt, leases free. Normal resume reaped one
helper (exit code 0), no remaining descendants. Fresh disk recheck and
only 32768 missing bytes transferred; exactly one pending quarantine item.
SHA-256 matched the fixture above. Total wall 1.966s, CPU 0.213s,
supervisor peak RSS 35240KiB, largest reaped child peak RSS 34600KiB;
these are not simultaneous group memory or production throughput.
Operator selected simulation: real isolated native engine and kernel
cleanup were exercised, volume discovery was substituted; physical ext4
not qualified. GitHub NEXUS validation 51887513094 success; Foundation
51887513073 still in progress at time of recording.
