# NEXUS Integration v0.8.0

## Scope
Local-first plugin registry, versioned manifests, explicit capabilities, disabled-by-default external integrations, MCP adapter and controlled HTTP API adapter. Guardian authorization is mandatory for invocation; credentials remain outside manifests and logs. External data is untrusted. No arbitrary plugin code loading in the initial registry.

## Acceptance
Validate manifests and reject unknown capabilities, enforce permissions at invocation, bound timeouts and responses, prevent unauthorized network access, expose desktop management, and test denial, cancellation and provider failures. MCP transport and external API execution require explicit configuration and separate validation.

## Validation scope

The backend tests exercise the authenticated GitHub route against a mock provider,
including declined confirmation, rejected extra fields, timeout handling and
Guardian stop. Transport tests cover approval replay, revocation while waiting
and the response size limit. The stateless MCP handshake is tested against a
mock server, including negotiation and rejected session and streaming responses.
An interoperability test also starts the MCP Python SDK server on loopback
HTTPS with a verified test certificate and exercises initialization and tool
listing over the network.

The native Tauri smoke test exercises authenticated backend health and verifies
that the local memory-search plugin starts disabled. The SDK schema test checks
that the registry and schema agree on each protocol and capability pair.

## Security review

The backend requires a trusted local client for integration routes. GitHub
access is restricted to a fixed endpoint and requires explicit confirmation.
Guardian approvals are scoped to the endpoint, expire and authorize one
request. Tests cover replay denial, revocation during a request and oversized
responses. The internal MCP adapter accepts exactly allowlisted HTTPS endpoints
and supports tool listing with separately approved requests.

The Bubblewrap probe runs a fixed diagnostic command. Third-party plugin
loading stays disabled until an execution runtime passes isolation and
resource limit tests. That runtime must demonstrate denial of access to host
files and credentials, network isolation, and termination under resource
exhaustion before the third-party isolation criterion can be closed.
