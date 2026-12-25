# V1.2.3 — Guardian and quarantine

R1: reconcile Guardian permissions, library master specification and existing security boundaries.
R2: define quarantine state machine and provenance records; default deny.
R3: private isolated storage, bounded copying, integrity verification and fail-closed publication.
R4: scanner adapter with explicit unavailable, error, suspicious and clean results; clean is not proof of safety.
R5: authorized review and release policy; no execution, automatic deletion or default permission grants.
R6: audit, interruption recovery, resource limits and regression tests.
R7: CI and isolated physical acceptance using harmless fixtures.
R8: operator-authorized integration.

Offline by default. No acquisition, live malware, external scanner upload, production installation or source deletion. Preserve originals and distinguish untrusted content from approved derivatives. Scanner dependencies remain subject to review. Catalog integration must not treat a hash as evidence of safety.
