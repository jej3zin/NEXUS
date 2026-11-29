# Integration SDK v0.8

Use the following HTTP contracts from a trusted local client. The API listens on
loopback and requires the per-user bearer token generated at backend startup.
Browser-origin requests are rejected. Read the token from the local Foundation
data directory and keep it out of manifests and logs.

## Register a manifest

Validate the payload against `manifest.schema.json` and send it as JSON with
`POST /api/v1/integrations`. For example:

```json
{
  "id": "example-catalog",
  "version": "1.0.0",
  "protocol": "mcp",
  "capability": "external.read"
}
```

A successful registration returns HTTP 201 with the manifest. Invalid payloads
return 422 and duplicate IDs or a full registry return 409.
`GET /api/v1/integrations` returns registered manifests with their current
`enabled` flag. External manifests are metadata. Registration grants no
execution or network permissions.

## Invoke the built-in memory search

The backend registers `memory-search` automatically and starts it disabled.
With Guardian authorization, send `{"enabled":true}` to
`POST /api/v1/integrations/memory-search/toggle`, then send
`{"query":"example"}` to `POST /api/v1/integrations/memory-search/invoke`.
The response contains up to five matching memories. A disabled plugin or
Guardian denial returns 403. Restarting the backend disables the plugin again.

## Request the fixed GitHub endpoint

Send `{"confirmed":true}` to
`POST /api/v1/integrations/github-public/read` only after local user
confirmation. The backend makes a single authorized HTTPS GET to
`https://api.github.com`. Unauthenticated requests return 401, declined
confirmation or Guardian denial returns 403, extra fields return 422, and
provider or transport failures return 503. An optional local credential is
read only when `NEXUS_GITHUB_AUTH=1`; its file must be owned by the current
user with mode 0600.

## MCP support

The internal adapter supports allowlisted endpoints using stateless HTTPS POST
with JSON responses and protocol version `2025-03-26`. It sends
`initialize`, validates the negotiated version, sends
`notifications/initialized` and supports `tools/list`. Each POST requires a
separate single-use Guardian approval for the configured endpoint. Stateful
sessions, SSE, stdio and tool execution are unavailable. No public API or
agent can invoke the adapter. Third-party plugin code loading is disabled.
