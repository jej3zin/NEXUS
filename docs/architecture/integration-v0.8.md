# NEXUS Integration v0.8.0

## Scope
Local-first plugin registry, versioned manifests, explicit capabilities, disabled-by-default external integrations, MCP adapter and controlled HTTP API adapter. Guardian authorization is mandatory for invocation; credentials remain outside manifests and logs. External data is untrusted. No arbitrary plugin code loading in the initial registry.

## Acceptance
Validate manifests and reject unknown capabilities, enforce permissions at invocation, bound timeouts and responses, prevent unauthorized network access, expose desktop management, and test denial, cancellation and provider failures. MCP transport and external API execution require explicit configuration and separate validation.
