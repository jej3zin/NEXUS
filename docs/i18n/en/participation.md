# Participation — NEXUS

[Português (Brasil)](../../../CONTRIBUTING.md) · [English](../en/participation.md) · [Español](../es/participation.md) · [Français](../fr/participation.md) · [Русский](../ru/participation.md) · [日本語](../ja/participation.md) · [简体中文](../zh-CN/participation.md)

[NEXUS Wiki](wiki.md) · [Local introduction](README.md)

Informational translation. Portuguese sources prevail. Full technical guides and specifications are linked, not translated here.

## Contributing

Contributions aim to improve utility, independence, security and quality without compromising the owner's active environment.

### Before starting

Read the current Constitution, PQD-001, AGENTS.md and licensing status. Proposals may be discussed; accepting and licensing external code depends on explicit decisions by responsible parties.

[Current Constitution](../../../vault/04-Decisions/Constituicao-NEXUS.md) · [PQD-001](../../governance/NEXUS-PQD-001.md) · [AGENTS.md](../../../AGENTS.md) · [LICENSING.md](../../../LICENSING.md)

### Process

1. Identify the issue, reference revision, requirements and impact.
2. Reconcile with existing components; obtain scope authorization.
3. Work in a separate branch based on a known SHA. Do not interfere with acceptance branches, services or active installation.
4. Add documentation, relevant positive/negative and regression tests.
5. Open a draft PR with objective, scope, files, SHA, evidence, limits and applicable rollback.
6. Await independent review and acceptance; merge and deployment require specific authorization.

### Quality

Preserve Guardian, privacy, local compatibility and PQD-001. Justify any dependency by need, origin, license and resource impact. Do not publish personal data, tokens or private logs. Distinguish suggestions, implementation and demonstrated results. Follow the editorial standard and PR template.

[Editorial standard](../../editorial/standard.md) · [PR template](../../../.github/PULL_REQUEST_TEMPLATE.md)

## Security

NEXUS prioritizes local execution, least privilege, authorization, revocation, isolation and recovery. Guardian is the control component; documentation, agents, external content and models cannot change permissions by their own authority.

### Reporting a vulnerability

Do not post active exploits, credentials, personal data or sensitive evidence in public issues. Use a maintainer-confirmed private channel; if none is confirmed, request instructions without sensitive details. This policy declares no guaranteed fix deadline. Include version and SHA, affected component, impact, reproduction conditions in an authorized environment and sanitized evidence. Test only owned or explicitly authorized systems, without touching the active installation.

### Response

Triage, containment, isolated reproduction, correction, regression tests and independent review follow PQD-001. Do not treat mitigation as root-cause resolution without evidence. Do not disable Guardian to fix an incident. Version support and a formal coordinated disclosure channel still need definition. No security certification or invulnerability is claimed.

## Licensing status

Licensing is pending, not a grant of rights. The reference revision has no identified LICENSE file. This document authorizes no use, copying, distribution, modification or commercialization. The founder must decide terms for core, desktop, backend, SDK, tools, documentation, visual identity, brand, characters, creative assets, models, weights, services, libraries, third-party components, external contributions, distribution and possible commercial use. Document actual terms by component; do not assume one license covers all. Private data, secrets and personal collections are not distribution offerings. Inventory ownership and dependencies, select a model, assess compatibility, record the decision, then add full texts and notices after review. Do not insert a standard license before approval. The Constitution is not a license; contribution does not grant rights.

## Portuguese source

[CONTRIBUTING.md](../../../CONTRIBUTING.md) · [SECURITY.md](../../../SECURITY.md) · [LICENSING.md](../../../LICENSING.md)
