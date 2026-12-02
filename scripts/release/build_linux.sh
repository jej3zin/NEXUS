#!/usr/bin/env bash
# Build from the reviewed source tree without installing system packages or launching NEXUS.
set -euo pipefail
if [[ "${1:-}" == "--help" ]]; then
  printf '%s\n' 'Usage: bash scripts/release/build_linux.sh [--allow-network]' 'Default: use cached dependencies only; --allow-network permits package downloads. No sudo or release publication.'
  exit 0
fi
if [[ $# -gt 1 || ( $# -eq 1 && "$1" != "--allow-network" ) ]]; then
  printf '%s\n' 'Invalid argument; see --help' >&2
  exit 2
fi
[[ "$(uname -s)" == Linux && "$(id -u)" != 0 ]] || { echo 'Run as an unprivileged Linux user.' >&2; exit 1; }
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
for tool in git python3 uv node npm cargo rustc; do
  command -v "$tool" >/dev/null || { echo "Missing prerequisite: $tool" >&2; exit 1; }
done
python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 12))'
[[ "$(node -p 'process.versions.node.split(".")[0]')" == "22" ]] || { echo 'Node.js 22 required.' >&2; exit 1; }
locks=(apps/backend/uv.lock apps/desktop/package-lock.json apps/desktop/src-tauri/Cargo.lock)
git ls-files --error-unmatch "${locks[@]}" >/dev/null
git diff --exit-code HEAD -- "${locks[@]}"
python3 scripts/release/release_preflight.py
if [[ "${1:-}" != "--allow-network" ]]; then
  export UV_OFFLINE=1 npm_config_offline=true CARGO_NET_OFFLINE=true
fi
(cd apps/backend && uv sync --locked && uv run --locked pytest -v)
(cd apps/desktop && npm ci && npm test && npm run build && cargo check --locked --manifest-path src-tauri/Cargo.toml && cargo test --locked --manifest-path src-tauri/Cargo.toml chat_stream::tests:: && npm run tauri -- build --no-bundle -- --locked)
git diff --exit-code HEAD -- "${locks[@]}"
printf '%s\n' 'Build complete. This is not authorization to publish or deploy a stable release.'
