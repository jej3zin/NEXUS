# Integration SDK v0.8

Validate manifests against manifest.schema.json. Register using POST /api/v1/integrations with local bearer authentication. GET lists manifests; POST /{id}/toggle enables supported built-ins; POST /{id}/invoke accepts a query. External manifests are metadata only and remain disabled. No arbitrary code loading. The experimental HTTPS and MCP adapters are internal building blocks, not public execution interfaces. Never put secrets in manifests. Local token files must be owned by the current user with mode 0600.
