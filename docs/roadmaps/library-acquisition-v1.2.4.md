# V1.2.4 — Content acquisition (R1)

**Base:** master merge 331347293c9147066108b70838e019173376b2c3 (PR #147).
**Branch:** feature/v1.2.4-content-acquisition. Owner authorized integration and advancement on 25 Dec 2026.

## Prior acceptance
R7c: 514 library tests and 39 subtests passed on Launcher Python 3.12.16; one collection warning. R7a real integrated Guardian and ClamAV workflow at R6 passed; R7d real pinned scanner on the corrected R7c head passed, no residual scanner units. Both PR workflows succeeded. Post-merge push workflows were in progress at kickoff. No local installation/deployment, no automatic release, no positive CLEAN qualification.

## Scope and ordering
Derived from docs/NEXUS_LIBRARY_MASTER_SPEC.md (LIB-05/13/16/22) and existing volume, catalog and quarantine components. This is an implementation plan, not new network authorization.
- R1: pure lifecycle and acceptance contract, no I/O.
- R2: persistent bounded queue, revision/CAS, provenance and policy references, idempotency, recovery; Guardian gates with no default grants.
- R3: disk admission and partial objects bound to configured volume UUID and trusted directory handles, space reservations, exact identity, restart and integrity checks; no root-disk fallback.
- R4: HTTP/HTTPS adapter qualification with synthetic loopback-only server in tests. No arbitrary outbound request by default; authorize exact source and destination policy, constrain redirects, DNS/address changes and response budgets, enforce TLS for public HTTPS, no implicit credential forwarding, proxy/environment inheritance or arbitrary local files. Strict range/validator checks for resume; mismatches fail closed.
- R5: BitTorrent adapter evaluation and isolated fixture qualification. No engine selected or installed yet. Explicit peer/IP exposure review and authorization; no DHT/trackers/peer discovery by default, no automatic seeding or upload, deny unsupported modes. Validate paths and piece integrity; stage exact files individually. Persistent seeding/reseeding is V1.2.5, not this module.
- R6: exact-byte quarantine handoff, deduplication without treating content hash as safety evidence, bounded concurrency, cancellation/revocation and recovery. Retain incomplete and staged bytes safely; no unconditional deletion, automatic catalog release, execution or playback.
- R7: synthetic regression, adversarial cases, operator-supervised real qualification only with separately authorized lawful sources; verify memory/CPU/disk and network budgets on EndeavourOS.
- R8: independent acceptance and owner-authorized integration, post-merge validation.

## R1 state contract
queued -> transferring -> verifying -> quarantined. Transfer completion is not verified or released. A future guarded workflow must prove exact-byte quarantine receipt before publishing quarantined; pure state transition does not establish this evidence. Pause/interruption during transfer or verification require requeue followed by new admission and authorization, not automatic restart. Failed, cancelled and quarantined are terminal for this job identity; no release edge, no endpoint, no production wiring. Cancellation does not itself authorize disposal.

## Acceptance
Test all state/event combinations, denial of unsupported transitions, invalid types and requeue behavior. Subsequent work must verify unauthorized/revoked network remains idle, absent or replaced volume cannot redirect writes, restart cannot reuse stale grants, hostile paths and redirects denied, truncated/oversized/changed responses never publish, and exact duplicates never bypass quarantine. Logs must omit credentials, private URLs and data; source provenance persisted under authorized local scope. No live download or dependency installation has been performed.

## R1 development evidence
Python 3.12.16: four focused unittest tests passed, including all 64 state/event pairs. Compileall passed. Only pure contract and tests added; no network client, queue, runtime permissions or production routes. The next implementation step is R2; broader CI and operator homologation pending.
