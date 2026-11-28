# NEXUS Strategic Planning & Task Orchestration — proposed v1.3.0

Status: proposed post-MVP scope awaiting approval. Not implemented.

## Objective
Extend the existing Agent Engine and approved skill catalog to plan, coordinate and evaluate complex multi-step projects with explicit user objectives and bounded autonomy.

## Architecture
- Persistent project and task graph: objective, owner, dependencies, milestones, acceptance criteria, status, resource budget and evidence.
- Validate acyclic dependencies, bounded graph size, allowed skills and tool contracts before execution.
- Planner proposes alternative strategies and decomposes objectives; distinguish assumptions from verified facts, record risks and uncertainty.
- Scheduler dispatches ready tasks through existing agents and approved skills, with bounded concurrency, deadlines, retries and cancellation.
- Re-evaluate plans using results and feedback; record revisions, explain changes and require explicit approval for material changes to objectives, scope, cost or permissions.
- Check Guardian at each sensitive action. Stop cancels queued work and requests cancellation of running work. Never claim cancellation reverses external effects.
- Persist checkpoints and execution identifiers; reconcile interrupted operations rather than blindly retrying non-idempotent effects.
- Local desktop project dashboard with progress, blockers, approval requests and audit trail. No unattended background execution by default.

## Dependencies
PRs #10–#14 must satisfy their acceptance gates and merge before release. Reuse Agent Engine, Guardian, LearningStore, resource admission, research and approved skill contracts. No new generic execution permissions.

## Acceptance gates
Test graph validation, dependency ordering, cancellation, bounded retries, resource admission, restart recovery, duplicate-effect prevention, permission denial, approval of material changes, and desktop integration. Use simulated agents first and a controlled Linux smoke test. Full CI on final HEAD, documented limitations, no critical blockers.
