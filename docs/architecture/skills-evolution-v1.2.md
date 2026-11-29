# NEXUS Skills & Supervised Evolution — proposed v1.2.0

Status: initial declarative implementation on PR #14; validation pending.

## Objective
Turn reviewed research, feedback and experience into reusable, versioned skills without granting new permissions or allowing uncontrolled self-modification.

## Architecture and scope
- Skill catalog: declarative, versioned definitions with identifiers, provenance, prerequisites, allowed capabilities, input/output contracts and lifecycle states (draft, validated, approved, active, retired).
- Skill proposals originate from reviewed learning records and user feedback. Research content remains untrusted; references identify the source and revision.
- Validate schemas and capability compatibility before evaluation. Reject unknown tools, permissions and dependencies. Use only tools already approved by Guardian.
- Evaluation harness: bounded simulated execution against fixtures, expected outputs, negative cases, regression checks and resource budgets. No arbitrary downloaded code execution.
- Explicit human review before activation or replacement; preserve versions and support rollback to the last approved definition. A rollback does not undo external effects.
- Integrate approved skill selection with Agent Engine, Memory and Learning; validate permissions for each invocation and honor Guardian stop/cancellation.
- Local catalog, audit records and desktop management; offline default. No automatic installation, permission escalation, autonomous code editing, model-weight training or changes to protected system goals.

## Dependencies
PR #10 integration and isolation gates, #11 stability/recovery, #12 stable MVP and #13 supervised research must be completed and merged. Rebase or retarget after predecessors merge. Scope requires approval before expanding beyond declarative skills.

## Acceptance tests
- Catalog persistence, version uniqueness, state transitions, invalid definitions and migration/rollback.
- Provenance, review and activation: unapproved skills never execute; rejected proposals never become active.
- Guardian denial, permission non-escalation, stop/revocation and cancellation.
- Fixtures for valid/invalid skill execution, untrusted content, resource budgets and regressions.
- Agent selection/invocation and desktop review integration with existing learning flow.
- All applicable CI jobs pass on the final HEAD; controlled target Linux smoke test, documented limits, no unresolved critical defects.

## Initial implementation
Fixed operations text.normalize (whitespace normalization) and memory.count (up to five literal local matches, no raw memory disclosure). Input text 1–200 characters, output determined by operation; no arbitrary expressions, scripts, code or external tools. Provenance requires approved LearningStore record and SHA-256 of its content. Immutable versions, draft -> validated -> approved/rejected, active pointer separate from approval. Fixed positive/negative simulated fixtures; explicit review and separate activation. Reactivation of an earlier approved version is definition rollback. 100 versions, latest 1,000 local lifecycle events, 1-second operation deadline with SQLite progress handler; Guardian checks on every operation and before returning, no new permissions granted by definitions. No automatic skill activation or external effects. Same-user confirmation is not independent human attestation. Version candidate 1.0.0 unchanged until release integration.

## Desktop and agent integration
The Skills panel selects an approved LearningStore record, proposes a new version, evaluates fixed fixtures, requests explicit approval/rejection and activation, supports deactivation and rollback by selecting a prior approved version, runs active skills and displays recent audit events. The agent tool skill_run accepts exact slug/version/text and cannot mutate lifecycle. A skill definition is a choice of built-in operation, not executable user code. Agent planning requires the identifier/version to be supplied in context; active skill discovery and local model suggestions are described in the extended implementation below. Native build and full Foundation lifecycle tests are pending.

## API
GET/POST /api/v1/skills; GET /audit; POST /{slug}/{version}/evaluate, /review, /activate, /deactivate, /run. Review and activation require confirmed=true (strict Boolean), review note required. The native authenticated local boundary is inherited from Foundation. The SDK contract is documented here, not a general workflow language. No remote integrations or new dependencies.

## Extended bounded skill composition
Five built-in operations; up to three distinct approved leaf text-transform dependencies pinned by slug/version. No recursive composition. Each dependency must be active for activation and execution; changing/deactivating a dependency blocks consumers until the pinned version is restored. A recipe requires explicit expected-output fixtures (up to eight). Evaluation uses fixed tests and candidate fixtures with simulated memory; compare the same candidate fixtures against two versions (not a benchmark or proof of semantic correctness). Agents discover only permitted active identifiers and operations, not untrusted descriptions. Optional Ollama suggestion reads at most 2,000 characters of an approved learning record and returns a validated operation/description preview; no tools, persistence, approval or activation. UI requires a separate proposal. No arbitrary code or network capability. Local model may be unavailable or suggest unsuitable operations; human review required.

## Declarative contract examples
Create a new version using POST /api/v1/skills with slug, description, kind, learning_id, dependencies and fixtures. Example recipe, assuming lower v1 is already approved and active:

```json
{"slug":"clean-text","description":"Normalize after lowercase","kind":"text.normalize","learning_id":"00000000-0000-4000-8000-000000000001","dependencies":[{"slug":"lower","version":1}],"fixtures":[{"text":"  HELLO  WORLD ","expected":{"text":"hello world"}}]}
```

The learning UUID is illustrative; use an existing approved record. POST /{slug}/{version}/evaluate, then /review with confirmed=true, decision=approved and a note, then /activate with confirmed=true. Compare against an earlier version using POST /{slug}/{version}/compare with baseline integer. GET /active returns only runnable permitted identifiers. POST /suggest takes learning_id and local model name, returns preview only. Failed fixtures preserve draft state and report; a changed definition requires a new version. If a pinned dependency becomes unavailable, the consumer remains selected but cannot execute until the dependency is restored. A persistent activation revision rejects an in-flight output even if a version was deactivated and reactivated during the run. Guardian revocation also rejects in-flight output. Restore an earlier approved version explicitly; no external side effects to undo.

## Verification
From apps/backend in the locked development environment: `uv run --locked pytest -v tests/test_skills.py tests/test_skills_api.py tests/test_skill_suggestions.py tests/test_skill_agent_planning.py`. Full Foundation CI and desktop smoke remain required. Test fixtures are local, provider calls simulated; no live Ollama quality or native build claim. The five operation types and one-level dependency composition are intentionally bounded, not general skill programming or model-weight evolution.
