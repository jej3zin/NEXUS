# NEXUS Strategic Planning & Task Orchestration — proposed v1.3.0

Status: bounded strategic planning, persistent task orchestration and desktop controls implemented; final integration validation pending.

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
Immutable project graph of 1–30 tasks, 50 projects total, DAG validation and acceptance criteria. Draft approval activates the project; manual tasks require explicit acceptance and skill tasks execute only by explicit request, using an exact already-approved active local skill. Results await human acceptance before dependents become ready. One claimed task globally, two attempts maximum, resource admission and Guardian checks, epoch/claim validation before result persistence. Pause/cancel invalidate claims; restart marks running tasks interrupted and pauses active projects. Explicit retry only for failed/interrupted bounded read-only operations; no background scheduler, arbitrary external effects or automatic retry. Skill deadline is inherited; 5-second elapsed check is not hard preemption. Audit is bounded to 2,000 events. Single backend process assumption. Material changes require a new graph and explicit approval. The extended implementation below adds strategic preview, advisory agents, milestones, bounded batches and revisions.

## Desktop and API
The Projects panel creates a local graph as JSON, lists projects, displays dependencies, acceptance criteria, status, attempts, progress, outputs and audit history. Explicit confirmation for approval, pause, resume, cancellation, skill execution, acceptance and retry. GET/POST /api/v1/projects; GET /{UUID} and /{UUID}/audit; POST /{UUID}/control/{approve|pause|resume|cancel}; POST /{UUID}/tasks/{key}/{run|accept|retry}. Native IPC uses fixed local routes. Single in-process lock remains held until execution exits even when claims are invalidated; pausing or cancellation discards the output but does not guarantee preemption of an already-started local read. Skill references are checked syntactically at proposal time and against the permitted active catalog at approval, resume and execution. Graphs are immutable; a revision is a linked new draft, approved separately. No unattended execution. Native build and full app test remain pending.

## Tests
From apps/backend: `uv run --locked pytest -v tests/test_projects.py tests/test_projects_api.py`. Test the real Guardian and SkillStore with resource admission simulated; full application tests and Linux smoke are separate gates.

## Extended implementation and limits
- Local Ollama preview (POST /api/v1/projects/preview): explicit confirmation, objective and optional approved feedback excerpt, current permitted skill catalog, strict JSON task graph and alternatives/risks/assumptions/milestones. No tools, persistence or execution. Maximum 90 s, 64 KiB response. Model output is advisory and risks are not independently verified.
- Tasks may be manual, a pinned approved skill, or a deterministic advisory role (planner, archivist, reviewer) using the existing AgentTasks.advisory contract. Advisory tasks do not invoke autonomous model tool loops or leave independent queued jobs. All outputs require acceptance.
- Plan attempt budget 1–60, max 2 per task; sequential batch of up to 3 already-ready automated tasks with explicit confirmation. Stop on first failure; completed outputs persist for review. Guardian epoch and project control revision prevent continued batch after stop or pause/resume. A single lock prevents concurrent project executions within the backend process. Budget counts attempts, not energy, elapsed CPU, tokens or financial cost; local RAM admission remains inherited. No periodic/background scheduler.
- Alternatives, risks and assumptions (up to 5 each), milestones (up to 10 existing keys), approved feedback UUID/digest. A linked revision requires paused predecessor, reason, exact checkpoint of tasks/accepted evidence/control revision. Approval atomically supersedes predecessor; stale checkpoints rejected. New graph starts pending; old evidence remains in predecessor and requires review, never copied as automatic acceptance. No external side effects or automatic retry. 
- Desktop shows strategy, milestones, attempts, review status, preview and batch controls, and prepares linked draft revisions. JSON editing is the initial interface; no visual DAG editor. Guardian stop remains available separately.

## Contract additions
POST /preview with objective, model, feedback_id (optional), confirmed=true. POST / with optional plan object containing alternatives, risks, assumptions, milestones, max_attempts, parent, reason, feedback_id; checkpoint and feedback digest are server-derived. POST /{UUID}/batch with keys and confirmed=true. Agent task arguments are {role,goal}, skill arguments {slug,version,text}. No permission or executable-code fields. Parent must be paused before revision; previous project is superseded only on approval. The current skill discovery limit is 20 permitted identifiers; references outside this returned catalog are not approved by this initial implementation.

## Validation commands
`uv run --locked pytest -v tests/test_projects.py tests/test_project_planning.py tests/test_projects_api.py` from apps/backend. Model calls are simulated in tests; live Ollama and full native Linux build/smoke remain separate gates. No claim of general autonomous planning or resource accounting.

## Reviewing interrupted work

Open the project again after a backend restart. The authenticated project detail
lists completed tasks, results awaiting review and the remaining attempt budget.
Resume changes the project state. Retrying an eligible task makes it available
for an explicit run. Both actions preserve the record of earlier attempts.

API clients read `GET /api/v1/projects/{project}`. For a paused project, pass
`recovery.resume` as `expected_checkpoint` with `confirmed: true` to
`POST /api/v1/projects/{project}/control/resume`. To reconcile a failed or
interrupted task, use its current `recovery.retry[key]` for
`POST /api/v1/projects/{project}/tasks/{key}/retry`. Read the detail again
after each change. A 409 requires a fresh review. A Guardian denial requires
the operator to check the current authorization before attempting the action.

The checkpoint covers the project in SQLite. Changes to an external Git
checkout require separate verification by the Developer workspace.
