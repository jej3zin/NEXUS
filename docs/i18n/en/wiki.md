# NEXUS Wiki

[Português (Brasil)](../../wiki/README.md) · [English](../en/wiki.md) · [Español](../es/wiki.md) · [Français](../fr/wiki.md) · [Русский](../ru/wiki.md) · [日本語](../ja/wiki.md) · [简体中文](../zh-CN/wiki.md)

NEXUS is a local personal AI project that combines knowledge and action under human control. Its architecture aims at technological independence, privacy, continuity and verifiable evolution.

[Local introduction](README.md) · [Contribution, security and licensing](participation.md)

Informational translation. Portuguese sources prevail. Full technical guides and specifications are linked, not translated here.

## Capabilities and skills

A skill is a bounded capability with inputs, expected outputs, an authorization scope and verification. Proposing a skill does not imply that it can be activated or executed.

### Documented foundation

| Domain | Reference |
| --- | --- |
| Local model chat | [Foundation](../../../README.md) |
| Agents and tools | [Agents](../../architecture/agents-v0.5.md) |
| Supervised learning | [Learning](../../architecture/learning-v0.6.md) |
| Memory | [Memory](../../architecture/advanced-memory-v1.6.md) |
| Declarative skills | [Skills v1.2](../../architecture/skills-evolution-v1.2.md) |
| Model selection | [Model Router](../../architecture/model-router-v1.7.md) |
| Organization and agenda | [Agenda](../../architecture/agenda-scheduler-v1.16.md) |
| Maintenance | [Self-maintenance](../../architecture/self-maintenance-v1.0.1.md) |

These references describe particular revisions, with limitations and pending work. The described skill implementation starts with fixed operations, immutable versions, fixture tests, and separate review and activation; it is not an arbitrary execution language. Acceptance of each revision requires its own evidence.

### Expansion families

| Family | Example objectives |
| --- | --- |
| Writing and language | books, writing, editing, translation, scripts, editorial research |
| Development | programming, original games, websites, apps, tests and documentation |
| Audiovisual and marketing | images, illustration, design, video, audio, advertising and presentations |
| Knowledge and productivity | library, research, project organization, agenda, spreadsheets and analysis |
| Networks and privacy | VPN, P2P, decentralization, authorized sharing and privacy |
| Defensive security | auditing, diagnosis and vulnerability analysis in authorized environments |
| Local operation | supervised automation, backups, maintenance and monitoring |

These are expansion objectives, not fully delivered features. Adoption depends on priority, authorization, hardware, usage rights, integration and acceptance. NEXUS independence remains the operational priority. A skill must not grant permissions, bypass Guardian, conceal failures or exceed authorized scope.

## Architecture

Foundation combines a native interface and local services. The strategy is to keep the operational core independent of a single provider and allow controlled integrations.

| Layer | Responsibility |
| --- | --- |
| React/Tauri desktop | interaction, state display and user controls |
| FastAPI backend | authenticated local API, rules, persistence and orchestration |
| SQLite | persistent data and local records |
| Ollama | local chat inference; models and requirements vary |
| Guardian | authorization, revocation and interruption |
| Agents, memory and skills | supervised capabilities and bounded scope |
| Mission | proposal for coordination of persistent objectives, without duplicating existing engines |

Conceptual flow: user → desktop → backend → authorization and capability selection → bounded execution → result and evidence. This is an architectural view, not proof of coverage of every mechanism. Offline by default does not mean every external integration works without the internet.

[Ecossistema](../../ECOSYSTEM.md) · [Guardian](../../architecture/guardian-v0.4.md) · [Mission](../../architecture/nexus-mission.md) · [NCP-001](../../roadmaps/NCP-001.md)

## Getting started

Foundation targets local Linux. Development uses Python 3.12+, uv, Node.js 22, npm, Rust/Cargo and Tauri 2 libraries. Chat uses Ollama with a locally installed model. Hardware and memory depend on model and use case; no unvalidated minimum requirement is published here.

Follow the linked commands and installation/recovery guide for backup and rollback; managed installations have their own procedures. Keep the API on loopback.

[Local introduction](README.md) · [Backend](../../../apps/backend/README.md) · [Desktop](../../../apps/desktop/README.md) · [Installation and recovery](../../guides/mvp-installation-recovery.md)

Check the available model, permissions, resources and revision. Revoke unneeded authorizations. Do not share tokens or the private database. Validate in isolation before updating the active installation. If a failure occurs, preserve logs and SHA. A PR or passed CI is not physical Launcher acceptance.

## Governance

Owner authority, human control, verifiable truth and security guide NEXUS evolution. Independence is operational and technological, never independence from the owner's will. The constitution approved 1 December 2026 remains in force; R2 is a founder-review draft without automatic normative effect. Normative changes require explicit decision. Documentation does not delegate permissions or authorize publication, merge or deployment.

- [Constitutional reference](../../../CONSTITUTION.md)
- [Current Constitution](../../../vault/04-Decisions/Constituicao-NEXUS.md)
- [R2 draft translation](constitution-r2.md)
- [PQD-001](../../governance/NEXUS-PQD-001.md)
- [NCP-001](../../roadmaps/NCP-001.md)
- [Contribution, security and licensing](participation.md)

## Portuguese source

[Wiki](../../wiki/README.md) · [Capabilities and skills](../../wiki/capabilities.md) · [Architecture](../../wiki/architecture.md) · [Getting started](../../wiki/getting-started.md) · [Governance](../../wiki/governance.md)

## Technical references (Portuguese)

- [Agent roles](../../agents/README.md)
- [Editorial catalog of 36 skill categories](../../skills/README.md)
- [Technical architecture index](../../architecture/README.md)

These categories are not executable skills and the documents do not confer permissions.

- [Technical navigation and capability families](technical-overview.md)
