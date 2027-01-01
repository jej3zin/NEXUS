# NEXUS

[Português (Brasil)](../../../README.md) · [English](../en/README.md) · [Español](../es/README.md) · [Français](../fr/README.md) · [Русский](../ru/README.md) · [日本語](../ja/README.md) · [简体中文](../zh-CN/README.md)

[NEXUS Wiki](wiki.md) · [Contribution, security and licensing](participation.md)

**Local, evolving personal intelligence under human control.**

NEXUS (Neural Engine for eXecution, Understanding and System) is a personal AI assistant project bringing conversation, memory, knowledge, planning, tools and agents together on your computer. It aims to operate without mandatory reliance on cloud AI. Its purpose is to turn knowledge into verifiable actions with explicit permissions, records and recovery—not to replace human authority.

## What makes NEXUS different

- Local-first: local processing by default, optional external integrations.
- Human control: Guardian enforces authorization, revocation and stopping; skills do not grant permissions.
- Technological independence: replaceable models and tools are an architectural goal, not universal compatibility.
- Continuity: persistent memory, supervised learning, execution records and recovery.
- Verifiable evolution: quality criteria, tests and independent review.

## Capabilities and direction

- Conversation and knowledge: local Ollama chat, persistent memory and supervised learning.
- Organization and execution: agents, planning, tasks, resources and controlled integrations; availability varies by revision.
- Skills: versioned declarative operations, separate review and activation; not arbitrary code execution.
- Development: supervised development and validation; independence and resilience still require proof.
- Expansion goals: writing and editing, books, original games, websites, images, video, audio, advertising, VPN, P2P, authorized sharing and defensive security research. These are not all delivered or accepted.

## Architecture and Linux

Foundation is the official local software line. React/TypeScript/Tauri (Rust) desktop, Python/FastAPI backend, SQLite storage, local Ollama chat. Legacy history and backups are preserved. Requirements for development: Python 3.12+, uv, Node.js 22, npm, Rust/Cargo, Tauri 2 Linux dependencies, Ollama with a local model. Keep services on loopback; hardware requirements vary with models.

Backend: `127.0.0.1:8765` · SQLite: `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`.

Start the backend and desktop from the repository root in separate terminals:

```bash
cd apps/backend
uv sync --locked
uv run --locked python -m uvicorn nexus.main:app --host 127.0.0.1 --port 8765
```

```bash
cd apps/desktop
npm ci
npm run tauri -- dev
```

From the repository root, run `bash scripts/validate-foundation.sh` for backend and frontend tests and frontend build; `--native` adds Rust chat transport tests (including Guardian interruption), native build and Tauri window smoke test. Standalone autostart `scripts/install-autostart.sh --enable-standalone` enables only the backend for the next session, without starting services; do not use it with a managed installation. Foundation does not migrate legacy databases on startup.

## Documentation and participation

- [Canonical Portuguese README](../../../README.md)
- [Wiki (Portuguese)](../../wiki/README.md)
- [Capabilities catalog (Portuguese)](../../wiki/capabilities.md)
- [Installation and recovery](../../guides/mvp-installation-recovery.md)
- [Roadmap](../../roadmaps/README.md)
- [Constitution — governing framework](../../../CONSTITUTION.md)
- [Constitution revision 2 — informational translation](constitution-r2.md)
- [PQD-001](../../governance/NEXUS-PQD-001.md)
- [Contribution](../../../CONTRIBUTING.md)
- [Security](../../../SECURITY.md)
- [Licensing status](../../../LICENSING.md)
- [Agent instructions](../../../AGENTS.md)

The project is under development and progressive acceptance testing. Proposed features are not available by implication; a candidate is not an installed release. Final licensing is pending. The Portuguese source governs; technical specifications and policies linked here may be in Portuguese or English.
