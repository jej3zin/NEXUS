# Local Developer (issue #47)

The desktop records and read-only sandbox operations work without a remote or token. The trusted terminal controller is intentionally not registered as an agent tool or HTTP approval endpoint. Run it from the installed backend environment as the local operator:

```sh
python -m nexus.developer_controller demo init
# Place files in ~/.local/share/nexus/foundation/workspaces/demo (or XDG_DATA_HOME).
# Stage the specific files with local Git, then:
python -m nexus.developer_controller demo commit "Initial commit"
python -m nexus.developer_controller demo branch feature
# Edit and stage the intended files, then commit.
python -m nexus.developer_controller demo commit "Feature"
python -m nexus.developer_controller demo review main
# Switch to main using local Git; merge requires the exact recorded base and head.
python -m nexus.developer_controller demo merge REVIEW_ID
python -m nexus.developer_controller demo release v1.0.0
python -m nexus.developer_controller demo backup > developer-backup.json
# Restore only into an initialized, empty, disposable Foundation profile:
python -m nexus.developer_controller demo restore developer-backup.json
```

Review and write commands require terminal confirmation and Guardian authorization; no non-fast-forward merge is provided. Restored approval records are reopened. Source archives and SHA256SUMS are exported into the private Foundation developer-exports directory. A source archive is not a compiled package.

Execution uses fixed tasks, Bubblewrap namespaces, no host credentials or network, read-only workspace for tests, and process resource limits. No fallback to unsandboxed execution. Git write operations and artifact output use specifically scoped writable mounts. Bubblewrap/prlimit availability was tested by the operator on EndeavourOS, not this implementation.

Known outstanding requirements: versioned build manifests and persisted SHA-linked execution logs, fully interactive desktop Git approval, repository import and patch staging, conflict resolution, compiled packages, optional GitHub adapter, #48 integration, aggregate resource isolation and end-to-end native validation. Separate-process Guardian stop/resume races and review/merge concurrency need further hardening before production. This is not full acceptance of #47.
