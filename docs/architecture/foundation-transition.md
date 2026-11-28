# Foundation transition

The existing app/backend and app/frontend remain the production application. apps/backend and apps/desktop are an isolated experimental Foundation, not a replacement. Do not run migrations against the existing database. Foundation listens on 127.0.0.1:8765 and stores its schema under XDG_DATA_HOME/nexus/foundation. The existing application remains responsible for chat, agents and user data. Future consolidation requires explicit API contracts, migration and regression tests before retiring either implementation.

The Foundation exposes only non-sensitive health metadata; browser origins and non-loopback Host headers are rejected. Health requires a per-user bearer token read by the native client; processes running as the same user remain trusted. Before adding any private or mutating endpoint, extend authentication coverage and add audit persistence. Never expose the service beyond loopback.

Merge gate: both CI workflows pass, native desktop smoke test on EndeavourOS, dependency lockfiles reviewed, and no regressions in existing app.
