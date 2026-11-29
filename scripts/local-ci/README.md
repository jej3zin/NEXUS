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
