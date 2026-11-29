# NEXUS Autonomous Research & Learning — v1.1.0

## Implementation
Local authenticated Research API and desktop panel. GitHub capture supports exact commit SHA and regular UTF-8 text files up to four path components. Git tree traversal rejects symlinks, submodules, incomplete trees and invalid object references. Each capture performs at most seven GET requests, 75 s total, 24,000 bytes per file; 100 evidence records, one capture at a time per process. Fixed anonymous HTTPS endpoints; no redirects, credentials or arbitrary URLs. Every request requires scoped Guardian approval; stop/resume revokes the original epoch.

A deterministic local planner orders up to three explicitly selected files, prioritizing README and license files. Preview the scope and request budget before authorizing execution. Maximum 21 requests, 120 s total, no expansion or automatic retry. Failure leaves only completed evidence, visible in the list. The existing local agent planner can propose an offline research_plan using a strict tool contract for explicitly scoped repository, commit and files. Its result requires separate human review and confirmation in the Research panel; the agent has no research capture or network tool. This is bounded planned automation, not open-ended autonomous research.

Read-only documentation adapter: fixed catalog RFC 2119, RFC 8174, PEP 20, anonymous HTTPS GET, text/plain or text/html only, no browser JavaScript or subresources, no arbitrary navigation. Raw content stored as evidence and displayed as escaped text; SHA-256 identifies the captured bytes, not an immutable upstream revision. HTML parser extracts text locally without loading assets.

Static analysis: Python AST symbols and imports, lexical heuristics for other supported languages, headings and size statistics. Draft structural summary contains only deterministic counts and method; no remote instructions or model tool calls. License evidence captured from the same Git revision can be linked to a report; reported SPDX is not verified licensing, and source-specific exceptions require independent human review. Knowledge proposals require explicit submission and remain pending in LearningStore with confidence 0. No downloaded code execution, automatic installation, autoapproval or promotion. Evidence deletion does not remove existing proposals/memory.

## API
POST/GET /api/v1/research/evidence; GET/DELETE /evidence/{UUID}; POST /evidence/{UUID}/propose; GET /evidence/{UUID}/analysis; GET/POST /documents; POST /plans and /plans/run. Requests use the authenticated local native boundary and explicit confirmation for network actions. Desktop uses fixed IPC routes; escaped content only. Guardian stop interrupts network operations. Same-user confirmation is not independent human attestation.

## Gates and limits
#10–#12 acceptance before integration; no merge now. Tests of mocked transport, authorization, nested traversal, plan budget/revocation, deterministic analysis and license linkage. Full integrated API, native build, live documentation/GitHub smoke tests, CI and security review must be verified. No claim of general browser navigation, semantic understanding, automated legal clearance or open-ended agent research; extending these capabilities requires separate validation.

The live HTTP health regression test now matches the inherited MVP 1.0.0 contract. This is a test correction on this branch, not a new release.

## Verification commands
From apps/backend after the locked development environment is prepared:

```sh
uv run --locked pytest -v tests/test_research.py tests/test_research_transport.py tests/test_agent_tools.py tests/test_agent_planning.py
uv run --locked python -m nexus.research_smoke OWNER REPOSITORY COMMIT_SHA README.md --document rfc2119 --allow-network
```

The second command is optional, explicitly authorizes live network requests for the given scope, creates a temporary XDG data directory and does not touch the user's live database or install dependencies. Supply a valid public repository and exact commit; it is not a claim of live test success. Do not use production secrets or private repositories. Full desktop build and native smoke remain separate gates.
