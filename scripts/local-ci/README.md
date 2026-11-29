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
