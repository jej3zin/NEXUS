# R6 — Integrated audit and worker isolation (25/12/2026)

PR #147; parent eb3982b3f6b88e338b330c95ab302f5f620e9d2c. Development-only internal qualification.

## Previous acceptance
R5a local: 54 focused unit tests passed. Review and release evaluation are fail-closed; all byte exports remain blocked. R4 physical evidence unchanged; the reduced limit fixture did not generate an explicit ClamAV limit alert, so coverage remains unqualified.

## Audit findings and corrections
1. **Worker ownership was a caller prerequisite only.** Added cooperative, nonblocking exclusive flock on a separately opened private directory descriptor for staging, scan, interrupted-state recovery and advisory reconciliation. Same directory inode and private ownership/mode are checked; there is no new file inside quarantine. Real two-process contention verified. Trusted controller must bind each quarantine DB to the same directory; not a hostile same-UID security boundary.
2. **Scan publication previously reverified bytes at an old filename but did not bind the latest DB object mapping within publication.** Starting scan now reads mapping in the same transaction as transition. Captures full physical stamp from verified input; rejects altered mapping and replaced inode even if bytes are identical. Publication callback rechecks binding and file stamp before and after evidence insertion in the transaction; rollback on inconsistency, including a synthetic SQLite trigger. The existing metadata-only publication primitive remains internal and is not a physical attestation.
3. **Interrupted row recovery now requires both worker directory ownership and idle scanner admission** (no retained marker). R4.42 supervised marker reconciliation remains separate. Recovery requires explicit directory_fd keyword from trusted config, fresh Guardian authorization on the same epoch, current revision and object mapping. No automatic service stop or DB item release. Prior internal recovery callers must pass directory_fd; updated workflow test.
4. Advisory storage reconciliation now shares worker lock, flags hardlinked objects as unexpected and checks current mapping set before returning. Does not delete, repair, execute or export anything. It remains an advisory observation, not full hash audit of every file or proof against arbitrary noncooperating writers.

## Development evidence
9 new integration tests plus 54 prior focused unittest tests = 63 PASS. Uses actual Guardian, SQLite, isolated file copying/stamps, sealed snapshots, actual directory flock and benign child interpreter; scanner results are simulated, as is R4.42 manager confirmation in one fixture. Includes end-to-end staged input → suspicious evidence → review → blocked release; stale mapping, same-byte replacement, trigger-induced mapping change, concurrent stage/audit/recovery, retained marker, revocation and hardlinks. Compileall PASS. Full pytest suite unavailable here (pytest dependency not installed), CI or real scanner regression at this revision not claimed.

## Next gate
Run 63 focused tests on user's PC, then final R7 physical end-to-end candidate scan with harmless fixture, review and blocked release, cancellation/recovery, scanner idle and original preserved; broader pytest and CI still required before integration. Reasons for coverage are not yet persisted individually; no positive CLEAN or actual release, no production route or default grant.
