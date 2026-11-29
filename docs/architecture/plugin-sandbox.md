# Third-party plugin sandbox

Integration v0.8 supports the built-in memory search, a fixed GitHub read
and an internal MCP client for allowlisted endpoints. Third-party manifests
are metadata and cannot be enabled. Keep that behavior until the standalone
sandbox is ready.

## Acceptance criteria

- Define the supported plugin format, installation trust model and Guardian
  permissions before introducing a runtime.
- Run third-party plugins on Linux with a verified isolation boundary. Start
  with network access disabled and expose only the files and inputs needed for
  an explicitly authorized operation.
- Test denial of access to host files, credentials and the host network.
- Enforce and test resource limits, cancellation, timeout and cleanup.
- Verify that unsupported Linux configurations fail closed.
- Review the runtime and SDK contracts and record test evidence on a supported
  Linux host before enabling third-party execution.

The existing Bubblewrap diagnostic only checks whether a fixed command can run.
