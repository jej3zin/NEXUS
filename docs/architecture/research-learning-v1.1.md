# NEXUS Autonomous Research & Learning — proposed v1.1.0

Status: proposal for review, not an approved design or implemented feature.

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
