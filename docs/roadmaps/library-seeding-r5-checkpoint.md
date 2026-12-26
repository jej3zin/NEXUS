# NEXUS v1.2.5 — R5 durable synthetic upload accounting

Parent 4a0d4c0c9e4a27aeb0dceb116f3e8009fa336f62; draft PR #149,
feature/v1.2.5-library-seeding. Launcher R4: 767 tests and 634
subtests passed in 21.90s. Both R4 CI workflows succeeded.

## Scope and decisions

The existing R4 synthetic Unix stream adapter remains the only upload
path. No real content, filesystem payload input, external network,
native seeder, automatic scheduling or production state promotion.
Every new attempt requires distinct exact one-use UPLOAD approval,
unchanged eligible synthetic intent/profile, fresh byte and piece
verification, current PROPOSED plan and exclusive worker-directory
lease. Existing Guardian boundaries remain unchanged.

Dedicated seeding schema NXSE v2 adds an attempt ledger keyed by
request ID and opaque attempt scope digest, linked to exact plan
revision. Separate reserved (charged) and confirmed byte counts,
active/completed/recovered/legacy statuses. Exact schema validation.
Trusted provisioner can migrate exact v1 in a single transaction;
preserve plan/history metadata, debit the full existing limit for
every legacy plan because R4 had no accounting. No inference of
unused quota, no reset or refund. Empty v1 migrates normally.
Production DBs not migrated or touched.

Before a new attempt, require no active ledger entry, an unused
attempt identity, bounded ledger capacity and enough cumulative
remaining quota for a full synthetic transfer. After valid first
request, reserve each complete next piece in its own durable FULL
SQLite transaction BEFORE sending even the PIECE header. Require
the previous piece to be fully checkpointed before reserving another.
For each nonblocking payload write under Guardian publication,
recheck the plan, endpoint and exact committed reservation; update
confirmed bytes in the same SQLite transaction as the kernel write.
The reservation and checkpoint cannot be confused: if a crash or
rollback occurs after a kernel send but before commit, the earlier
reservation remains charged. Even unsent portions of an uncertain
piece are charged. No refund, no resend under same attempt identity.
Success requires exact full SHA-256 and full durable count; ledger
completed, no plan state promotion.

Read-only account reports cumulative charged, confirmed (accepted
by kernel, not peer acknowledgement), active count, attempt count,
remaining quota and opaque active key. Explicit independent
RECOVER_FIXTURE + READ permissions, exact current revision and active
key, private DB binding and exclusive directory lease required for
passive recovery. Recovery marks the attempt recovered without
refunding or granting upload; denied/cancelled or stale recovery
cannot proceed. STOP must be cleared by the operator. Recovery never
changes plan state, so PAUSED remains paused. Expired plans cannot
upload. Fresh PROPOSED synthetic attempt can retry only if enough
cumulative quota remains and new token is issued. No automatic restart.

R4 wire protocol does not provide trustworthy receiver persistence
acknowledgements. Consequently R5 deliberately restarts the full
synthetic stream on an independently approved new attempt, rather
than incorrectly skipping bytes on the basis of kernel confirmation.
Actual missing-piece continuation requires separately qualified
receiver persistence proof. Absolute expiration and per-attempt
rate/runtime/peer limits remain applied; cumulative budget applies
to payload bytes for this immutable plan, not a global limit across
new explicitly approved plans or external files. Trusted controller,
cooperative DB ownership and expected durable storage required; no
power-loss or malicious same-UID/root attestation. Physical ext4
remains deferred; do not remount the read-only volume.

## Development verification

R4 17 focused tests retained (positive no plan/history mutation,
now checks durable ledger; revocation test allows sufficient aggregate
quota and explicitly recovers abandoned attempt before next challenge).

Four new focused tests (21 total): successful exhaustion persisted
after DB reopen, duplicate-piece interruption and new approval after
recovery without quota refund (including denied/stale/mismatched/
busy recovery and token reuse), real child process abrupt exit after
actual kernel send before checkpoint commit (independent socket
read confirms sent prefix; reopen confirms reservation preserved,
confirmed zero, no residual lease, passive recovery then fresh
synthetic transfer), exact v1 migration preserving metadata with
full conservative legacy debit and idempotency. No raw files or
public connections used.

Full partial-workspace unittest regression: 326 collected, 30 modules.
Python 3.12.16: 325 passed, 1 skipped, 15.505s.
Python 3.13.5: 322 passed, 4 skipped, 15.160s.
Skips concern unavailable full application or FastAPI dependencies;
three pytest-only files excluded; changed modules compiled.
Full Launcher pytest and R5 CI pending. No master integration,
release or real upload.
