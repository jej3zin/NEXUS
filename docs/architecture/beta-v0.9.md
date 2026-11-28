# NEXUS Beta v0.9.0

## Release gates
- Integration PR must be validated and merged before Beta is merged.
- Verify offline chat, memory persistence, Guardian denial and stop, agent cancellation, learning review, resource admission and plugin permissions.
- Add consistent SQLite backups and tested restore, including failure recovery.
- Verify desktop startup, local Ollama and NVIDIA hardware manually.
- Measure latency and resource usage on target hardware; document limitations.
- Review dependency locks, migrations, security boundaries and release instructions.

External integrations and third-party execution must remain disabled until their security and protocol acceptance tests pass. No claim of production readiness without evidence.
