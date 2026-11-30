# Local CI/CD

## Managed release launcher (supervised provisioning)

The launcher is deliberately not enabled by any timer. It starts an already
provisioned release; it does not download, build, approve, or install code.

The stable data root is `${XDG_DATA_HOME:-$HOME/.local/share}/nexus` before
launch. Under this root the reviewed release layout is:

```text
security/guardian.db
security/migration.lock
managed/
  current -> releases/<full-commit-sha>
  releases/<full-commit-sha>/
    approved-release
    apps/backend/.venv/bin/python
    apps/desktop/src-tauri/target/release/nexus-desktop
  state/<full-commit-sha>/nexus/foundation/
```

The trusted provisioning process must create private directories (0700),
security files and approval markers (0600), install reviewed artifacts, and
prepare compatible per-release data. The launcher does not create approval
markers. A marker is a trusted local provisioning assertion, not a signature
or proof of artifact integrity. The launcher refuses pending installations,
invalid pointers, missing approval markers, or absent security state.
The backend and desktop share release-specific XDG data while the backend
continues to use the same independent Guardian database.

Do not use this launcher with unreviewed builds or during an installation
transaction. It does not yet coordinate with an exclusive lifecycle lock,
start/stop desktop processes as a group, provide a health-gated publication
barrier, or verify signed build provenance. Do not enable unattended
installation until those requirements and native Linux validation are met.


## Discovery modes

Install update_settings.py alongside monitor.py in the trusted monitor directory
before replacing monitor.py. Stop both discovery timers while replacing the
files. The existing remote service still requires the explicit allow-network
marker; the monitor checks it again before fetching. No mode grants network
access or installation permission.

The trusted local command `python3 ~/.local/lib/nexus-local-ci/update_settings.py`
shows the requested mode. Pass disabled, manual, supervised or autonomous to
persist that preference. Default is supervised. Manual discovery requires
the monitor's explicit --manual flag; disabled blocks even manual discovery.
Autonomous is only a stored preference until installation safety gates are
implemented and validated. Changing modes or removing the network marker
affects subsequent checks, not a Git fetch already running. The current
remote timer must still be stopped to interrupt an in-flight fetch.


## Release integrity gate

Install release_integrity.py beside launch-managed.py. Trusted provisioning must
retain the SHA-256 returned by tree_digest(release) in
managed/approvals/<commit-sha>.sha256 (private directory 0700, file 0600).
The launcher refuses an absent or mismatched digest. The inventory includes
file content, permissions and directory entries, including approved-release.
Use a quiesced staged tree containing only ordinary files and directories:
symlinks, hard links, special files and group/world-writable entries are rejected.
Package Python environments with actual copies rather than cache hard links;
ordinary venv layouts may need conversion. Real packaging is not yet validated.

A digest is not a signature or independent build provenance. The staging and
approval directories must remain outside candidate write access, and the
trusted provisioning process must coordinate with a lifecycle lock. This check
does not protect against arbitrary same-user writers after verification.
Unattended installation remains disabled.


## Managed service lifecycle

The trusted managed_services.py controller coordinates the two new user units:
nexus-managed-backend.service and nexus-managed-desktop.service. It uses the
same install.lock as the transaction controller, checks the persistent Guardian
generation, starts the backend first, checks its authenticated loopback health
and expected release SHA, then starts the desktop if requested. Startup errors
stop both managed units. The stop command is available even during installation.

Neither unit has an Install section: do not enable these as independent startup
services. They require reviewed and provisioned releases, a shared stable
security root, and, for the desktop, a graphical user session. Install all
trusted launcher dependencies together and use the same XDG_DATA_HOME in the
controller and user systemd environment. Stop any existing unmanaged Foundation
instance before testing. The controller does not stop processes outside its
two known units.

Use the controller only for already published releases. During a pending
installation the launcher still refuses to start; a separate isolated candidate
health check and publication/recovery adapter are required before wiring the
transaction controller. Direct systemctl starts are not a supported substitute
for the lifecycle controller. The health identity is a deployment sanity check,
not signed provenance. Systemd and the graphical session must be tested on
the target Linux before enabling installation.


## Isolated validation preflight

Run `python3 scripts/local-ci/sandbox-check.py --toolchain` as the normal user
to diagnose the exact minimal sandbox before approving candidate validation.
It checks network namespace separation, host-home and session socket isolation,
then the system executables required by the current plan. Selenium is resolved
by the locked backend environment with an offline uv overlay at smoke time.
It does not execute candidate code, install dependencies, or authorize a merge.
`system_tools_present` does not certify dependency caches or builds.
The validator records a blocked preflight instead of launching candidate
commands when the probe fails.

Use a dedicated private report directory (0700) on persistent storage, not
a RAM-backed /tmp. The candidate archive and source are staged in an isolated
temporary subdirectory there and cleaned up; its source and a fresh disposable
HOME are mounted into the candidate sandbox, not the reports or host home.
The disposable HOME persists only between checks of that one validation. Do not point the report
directory at an untrusted or shared location.

The current sandbox does not mount the user's uv/npm/Rust caches, rustup,
credentials, or user-local toolchain. A reviewed offline dependency provisioning
mechanism is still required before complete sandboxed validation can succeed
on a typical installation. Do not substitute host execution for sandbox
acceptance, and do not grant broad home access to solve missing dependencies.
Automatic installation and integration remain unavailable.

The first native preflight on EndeavourOS confirmed isolation and found the
system executables except tauri-driver. No system Selenium installation is
required by the corrected plan. Offline overlay resolution, toolchain versions,
and dependency-cache provisioning still need native verification.
