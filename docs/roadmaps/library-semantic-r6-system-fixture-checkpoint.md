# NEXUS V1.2.8 R6a — System ext4 synthetic fixture

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
parent `b18668c993b4a86dc73eed6035a7ad22486f58c7`.

## Owner-supplied status

External HDDs disconnected intentionally because of heat. R6 shell
preflight failed before pytest/native execution, as designed; no
external physical acceptance. Owner authorized temporary SSD use.
Launcher reports internal NVMe root ext4 and no external disks.
R5c remains accepted (996 tests, 1217 subtests); its exact evidence
is in the preceding R6 checkpoint.

## Alternative test scope

- Add explicit `--system-ext4-uuid` only to source challenge/crash
  qualification. Never combine with external physical volume args.
  Normal account only; canonical account home on the exact writable
  root ext4 mount, matching block device, device/inode/mount identity,
  at least 1 GiB available. Refuse other filesystems, mounts and UUIDs.
  Create a fresh private `nexus-r6-ssd-*` directory in account home
  exclusively; use only generated fixture bytes and databases.
- Keep real filesystem/SQLite/fsync and existing isolated native
  model, Guardian, STOP, drift, contention, SIGKILL, exact provenance
  and resource guards. Do not mount or touch external HDDs, edit the
  application's existing state or relax the production volume policy.
- Explicitly reuse the existing synthetic-volume adapter for library
  source discovery within the generated directory; do NOT register
  the system root as a production library volume. Retained evidence
  uses a separate schema and reports `physical_ext4=false`,
  `system_ext4_fixture=true`, `volume_discovery_substituted=true`,
  `production_qualified=false`. Real root filesystem UUID is recorded
  separately from the synthetic volume ID. Distinct final PASS messages.
- Keep original R6 external physical mode and acceptance gates.
  Each SSD test mode gets an isolated private directory and retained
  hash evidence; only the synthetic drift file's ctime is intentionally
  changed. Require complete service and cgroup collection logs, not
  the evidence file alone. No teardown of retained directories without
  authorization.

## Development evidence

Partial workspace, Python 3.12.16. Three edited parent blobs and three
unchanged dependencies verified against candidate revision. Focused
semantic suite final: 70 passed, 1.131s. Broad unittest suite final:
57 modules, 558 cases, 557 passed, one full-checkout skip, zero failures
or errors (23.535s). Three pytest-only scanner modules excluded because
pytest is unavailable. Tests exercise actual temporary filesystem,
SQLite, approval and real controller crash logic; native inference,
cgroup and system ext4 mount verification substituted in development.
No Launcher SSD execution yet, no dependency installation, no master
merge or production activation.

Launcher: validate exact system ext4 UUID for account home; run library
pytest and both native modes with `--system-ext4-uuid`, no external
physical arguments. Record independent evidence and resource outputs.
Next: read-only audit and full backend regression; external R6 physical
gate remains deferred until owner reconnects the HDD safely. No
production qualification pending that decision.
