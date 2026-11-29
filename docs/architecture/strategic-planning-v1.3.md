# NEXUS Strategic Planning & Task Orchestration — proposed v1.3.0

Status: initial persistent project engine and API implemented; further scope and validation pending.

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

## Initial implementation
Immutable project graph of 1–30 tasks, 50 projects total, DAG validation and acceptance criteria. Draft approval activates the project; manual tasks require explicit acceptance and skill tasks execute only by explicit request, using an exact already-approved active local skill. Results await human acceptance before dependents become ready. One claimed task globally, two attempts maximum, resource admission and Guardian checks, epoch/claim validation before result persistence. Pause/cancel invalidate claims; restart marks running tasks interrupted and pauses active projects. Explicit retry only for failed/interrupted bounded read-only operations; no background scheduler, arbitrary external effects or automatic retry. Skill deadline is inherited; 5-second elapsed check is not hard preemption. Audit is bounded to 2,000 events. Single backend process assumption. Material changes require a new graph and explicit approval. Agent planning, adaptive revisions, richer budgets and milestones remain pending.

## Desktop and API
The Projects panel creates a local graph as JSON, lists projects, displays dependencies, acceptance criteria, status, attempts, progress, outputs and audit history. Explicit confirmation for approval, pause, resume, cancellation, skill execution, acceptance and retry. GET/POST /api/v1/projects; GET /{UUID} and /{UUID}/audit; POST /{UUID}/control/{approve|pause|resume|cancel}; POST /{UUID}/tasks/{key}/{run|accept|retry}. Native IPC uses fixed local routes. Single in-process lock remains held until execution exits even when claims are invalidated; pausing or cancellation discards the output but does not guarantee preemption of an already-started local read. Skill references are syntactically validated at proposal time and authorized against the active catalog at execution. The graph is immutable; an alternative plan is a new draft, not automatic revision. No unattended execution. Native build and full app test remain pending.

## Tests
From apps/backend: `uv run --locked pytest -v tests/test_projects.py tests/test_projects_api.py`. Test the real Guardian and SkillStore with resource admission simulated; full application tests and Linux smoke are separate gates.
