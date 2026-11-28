# NEXUS Agents v0.5.0

Initial scope: typed agent tasks, explicit lifecycle, bounded queues, planner/executor separation, Guardian authorization and audit. No arbitrary tool execution or external access until isolation and scoped approvals are validated. Persistent task state, cancellation and regression tests are required before merge.

Implemented: bounded persistent queue, explicit run/cancel, interrupted state on restart, Guardian checks and native desktop panel. Roles currently return deterministic advisory templates, not LLM-generated plans. No autonomous scheduler, external tools, or general execution. Single backend process assumed. CI and native smoke validation pending.
