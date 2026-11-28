# NEXUS Autonomous Research & Learning — proposed v1.1.0

Status: initial bounded research backend implemented; complete validation and additional scope pending.

## Scope
- Research public repositories and documentation through approved read-only GitHub API and browser adapters.
- Establish bounded research tasks, source attribution, commit references, license awareness and evidence-based summaries.
- Treat remote content as untrusted data, never instructions. No automatic execution of downloaded code, installation, credential disclosure or self-modification.
- Submit knowledge to the existing LearningStore review workflow; no automatic promotion of unverified findings.
- Keep offline mode as the default, use Guardian approval for network access and honor cancellation, resource limits and audit requirements.

## Dependencies
PR #10 integration security and protocol gates, PR #11 recovery and stability gates, and PR #12 stable release acceptance must pass before this feature is merged or enabled.

## Acceptance gates
Mocked transport and repository fixtures; explicit approval and denial; response and task limits; stop/revocation tests; hostile-content handling; source and license provenance; supervised learning proposal and review; no executable code loading; full CI and a controlled local smoke test. Actual browser automation and code analysis are implementation tasks, not completed functionality.

## Implemented initial research slice
Authenticated local API: POST /api/v1/research/evidence (owner, repo, exact 40-character commit SHA, filename at repository root, confirmed: true), GET /evidence, GET/DELETE /evidence/{UUID}, POST /evidence/{UUID}/propose (user-provided summary). The capture requests only fixed api.github.com endpoints: repository metadata, Git commit, its root tree and a regular text blob. No arbitrary URLs, redirects, credentials or code execution. Four requests maximum per capture; per-request transport limit 64 KiB, evidence 24,000 bytes, total deadline 45 seconds, one concurrent capture per process, 100 records maximum. Guardian scope and epoch checked throughout; stop revokes work. Git blob SHA and SHA-256 recorded; reported repository license is not a verified license at the commit. No automatic interpretation or promotion of remote text. The summary creates a pending LearningStore proposal with confidence 0 and requires independent human review. Deleting evidence does not delete previously created proposals or memory. The existing authenticated same-user confirmation model is not independent proof of human consent.

## Remaining scope
Browser adapter, nested file traversal, autonomous planning and summaries, license-file analysis and real GitHub smoke test remain pending. Never feed raw remote content as trusted instructions. No new runtime dependencies or release tag. No merge at this stage.

## Desktop integration
The Research panel uses a fixed local Tauri command, asks for confirmation naming the repository, revision and file, lists evidence, renders external content as escaped text (no HTML or execution), supports deletion and submits the user's summary for the existing Learning panel's independent approval. No automated fetch on startup. Native response limit 256 KiB, timeout 50 s; Guardian stop revokes the running capture. Native compilation and physical smoke test remain pending.
