# Guardian v0.4 experimental

The local authenticated API enforces explicit action permissions and persists authorization decisions without request payloads. Emergency stop persists across restarts and denies new protected actions. Streaming checks the stop state between provider chunks; this is not immediate process termination. Resume requires an authenticated local request. Same-user processes remain trusted.

Approval-required actions are denied until a scoped approval mechanism exists. No shell, external network or file-write execution capability is enabled by this change. OS sandboxing, scoped single-use approvals, desktop controls, audit retention and immediate cancellation remain required before enabling execution. Audit is local SQLite, not tamper-proof.

Internal single-use scoped approvals expire after 60 seconds and are revoked on stop. No HTTP approval issuance or external execution is exposed. Chat polls stop/epoch while waiting for stream chunks; provider connection setup and external Ollama computation are not guaranteed to terminate immediately. A fixed Bubblewrap diagnostic fails closed if unavailable; this is not a general-purpose execution sandbox. Native sandbox validation is pending.
