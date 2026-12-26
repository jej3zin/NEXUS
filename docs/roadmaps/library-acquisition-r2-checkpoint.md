# V1.2.4 R2 — Durable acquisition metadata (25/12/2026)

PR #148; parent 9c6bb5476de83bd47b6380588737b36b468eab80. No network access or production wiring authorized in this stage.

## Implementation
- Dedicated SQLite application ID and schema v1; refuse unknown/mixed schemas. Schema initialization is trusted provisioning, not a public action.
- Immutable request identity (32 lowercase hex), protocol, opaque SHA-256 source/policy record references and positive signed-64-bit byte budget. References are not authorization; the source registry/actual destination binding is future work. No URL, token, credentials or filename fields.
- Idempotent equal requests; conflicting reuse fails; stable initial FIFO sequence, bounded keyset pages of at most 128; requeues keep original position. Total 1024 retained jobs (including terminal) and 256 revisions per job, without automatic purging. Final revision budget reserved for a safe stop, no requeue at exhaustion; a separately authorized new job is required. Exhausted capacity fails closed; future maintenance retention policy not defined.
- State CAS and history append in one transaction/savepoint. No callable guarded START or quarantine-confirmation path; active stop needs a worker workflow. Backend-private low-level transitions are not authorization or receipt proof.
- Independent Guardian enqueue/read/control/recover actions; no grant added to default policies. Short publication under current epoch, rollback on cancellation or revocation. SQLite writer wait outside publication lease and trusted connection busy timeout capped at 250 ms.
- Explicit recovery marks one matching active row interrupted, not queued. A cooperating worker lease on the same private database directory blocks racing recovery, reused from quarantine. This assumes a trusted provisioned DB connection in that directory and all future workers retaining that lease through teardown. Not a proof against arbitrary same-UID writers or orphaned external processes; service recovery needs further qualification before network launch. Resume does not carry old approvals.

## Development evidence
Python 3.12.16: 18 acquisition tests (4 R1 + 14 R2), and 69 existing targeted quarantine/scanner tests = 87 passed. Tests use actual SQLite file reopen, independent connections, transaction rollback, real Guardian, real subprocess directory lock, synthetic worker metadata transitions, cancellation and revision/capacity bounds. Python 3.13.5: 18 acquisition tests passed. Compileall passed. Full library pytest not run here (dependency absent), CI and independent local acceptance pending. No network access, real transfer, scanner activation, permission grant, file deletion or production DB mutation.

## Next
R3 storage/volume identity and reservation contract, before any transfer adapter. Keep quarantine fail-closed. Verify PR #147 post-merge CI separately.
