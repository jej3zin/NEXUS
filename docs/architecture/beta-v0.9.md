# NEXUS Beta v0.9.0

## Release gates
- Integration PR must be validated and merged before Beta is merged.
- Verify offline chat, memory persistence, Guardian denial and stop, agent cancellation, learning review, resource admission and plugin permissions.
- Add consistent SQLite backups and tested restore, including failure recovery.
- Verify desktop startup, local Ollama and NVIDIA hardware manually.
- Measure latency and resource usage on target hardware; document limitations.
- Review dependency locks, migrations, security boundaries and release instructions.

External integrations and third-party execution must remain disabled until their security and protocol acceptance tests pass. No claim of production readiness without evidence.

## Foundation database recovery

From `apps/backend`, pass an existing Foundation database and a new destination
file to the backup command. The destination directory must already exist.

```sh
.venv/bin/python -m nexus.database_backup /path/to/live/nexus.db /path/to/backup.db
.venv/bin/python -m nexus.database_backup /path/to/backup.db /path/to/recovery/nexus/foundation/nexus.db
```

For verification, start Foundation with `XDG_DATA_HOME=/path/to/recovery` and
check health and recovered data. This keeps the original data directory
available if the recovery fails. The command refuses to overwrite an existing
destination.

The copy uses SQLite's backup API, includes committed WAL data and verifies
integrity and the Foundation schema version before publishing a private
file. The snapshot contains database records and needs private storage. The
API token, integration token files and Vault exports are separate from SQLite
and are outside this backup.

After an abrupt stop, preserve the database and any adjacent WAL/SHM files
together. Run the recovery command against that database and publish the copy
to a fresh directory. SQLite recovers committed transactions from the WAL.
The regression suite verifies that uncommitted changes are discarded and
that corrupt, incompatible, or timed-out copies produce no destination file.
Foundation schema changes require an explicit migration procedure.
