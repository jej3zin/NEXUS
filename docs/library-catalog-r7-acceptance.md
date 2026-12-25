# V1.2.2 R7 physical acceptance

Use the exact reviewed commit in an isolated checkout. Do not install or replace NEXUS.
Use private temporary application state on the local SSD. Never create fixtures on existing library volumes without explicit operator consent.

## Gates

1. Both CI workflows pass at the exact acceptance revision.
2. Run targeted library tests in the locked backend environment.
3. Verify actual ext4 and exFAT volume identities using the approved UUID and mountpoint; reject root and mismatched UUID.
4. Read a bounded root directory page from each available volume. Report counts only, not private filenames.
5. For an operator-selected existing regular file, verify SHA-256 through pinned descriptors with explicit byte and time limits. No full disk traversal.
6. Use a separate temporary fixture for complete catalog lifecycle, pagination, restart, backup and recovery. Fixture is not a substitute for physical volume validation.
7. Verify disconnect and remount behavior only when operator confirms safe unmount and no active writes. Do not force unmount.
8. Record elapsed time and peak RSS for bounded operations; no universal performance claim.
9. Verify the installed NEXUS version and services remain unchanged.

## Stop conditions

Unexpected mount, changed file, cancellation, permission failure, insufficient budget, CI failure or unsafe state path: stop and report. Never delete source data or infer missing files from disconnected volumes.

## Known limits

No UI or scheduler, no automatic restore activation, cooperative deadlines and worker lock, no atomic filesystem snapshot. Large directories require repeated enumeration; very large files may require a higher explicit budget. No claim of full library throughput from a bounded test.
