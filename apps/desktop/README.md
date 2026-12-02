# NEXUS Foundation Desktop

Start the [Foundation backend](../backend/README.md) on `127.0.0.1:8765`.
With Node.js 22, npm, Rust/Cargo and the Linux Tauri build prerequisites
installed, run from this directory:

```sh
npm ci
npm run tauri -- dev
```

For local validation or the native smoke test, see the
[repository README](../../README.md).

On Linux, launch the built desktop and its backend in a separate local profile
with `python3 scripts/start-profile.py trabalho` from the repository root.
See [Foundation profiles](../../docs/architecture/profiles-personalization-v1.19.md)
for storage, session modes and private-session retention.
