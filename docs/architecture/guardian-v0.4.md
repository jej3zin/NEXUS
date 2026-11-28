# Guardian v0.4 experimental

The local authenticated API enforces explicit action permissions and persists authorization decisions without request payloads. Emergency stop persists across restarts and denies new protected actions. Streaming checks the stop state between provider chunks; this is not immediate process termination. Resume requires an authenticated local request. Same-user processes remain trusted.

Approval-required actions are denied until a scoped approval mechanism exists. No shell, external network or file-write execution capability is enabled by this change. OS sandboxing, scoped single-use approvals, desktop controls, audit retention and immediate cancellation remain required before enabling execution. Audit is local SQLite, not tamper-proof.
