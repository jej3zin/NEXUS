#!/usr/bin/env bash
set -euo pipefail

usage() {
    printf 'Usage: %s [--native]\n' "$0"
    printf 'Run the Foundation backend tests and desktop frontend checks locally.\n'
    printf 'Use --native to also run the full Rust test suite, build and smoke-test Tauri on Linux.\n'
    printf 'Set CARGO_TARGET_DIR to choose where the native build is stored.\n'
}

native=false
case "${1:-}" in
    "") ;;
    --native) native=true ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac
if (( $# > 1 )); then
    usage >&2
    exit 2
fi

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
backend="$repo_root/apps/backend"
desktop="$repo_root/apps/desktop"
backend_python="$backend/.venv/bin/python"

required_tools=(uv node npm openssl git)
if "$native"; then
    required_tools+=(cargo tauri-driver WebKitWebDriver xvfb-run xauth)
fi
for command in "${required_tools[@]}"; do
    if ! command -v "$command" >/dev/null; then
        printf 'Required tool unavailable: %s\n' "$command" >&2
        exit 1
    fi
done

lockfiles=(apps/backend/uv.lock apps/desktop/package-lock.json apps/desktop/src-tauri/Cargo.lock)
# Compare tracked lockfiles to the candidate, including staged changes.
git -C "$repo_root" diff --exit-code HEAD -- "${lockfiles[@]}"

printf '\n== Foundation backend ==\n'
(
    cd "$backend"
    if [[ -f uv.lock ]]; then
        UV_PROJECT_ENVIRONMENT="$backend/.venv" uv sync --locked --no-install-project
    else
        uv venv --allow-existing --python 3.12 .venv
        uv pip install --python "$backend_python" -r pyproject.toml --group dev
    fi
    "$backend_python" -m pytest -q
)

printf '\n== Desktop frontend ==\n'
(
    cd "$desktop"
    if [[ -f package-lock.json ]]; then
        npm ci
    else
        npm install --no-package-lock
    fi
    npm test
    npm run build
)

if "$native"; then
    cargo_target="${CARGO_TARGET_DIR:-$desktop/src-tauri/target}"
    if [[ "$cargo_target" != /* ]]; then
        cargo_target="$PWD/$cargo_target"
    fi
    printf '\n== Native Tauri tests and smoke test ==\n'
    (
        cd "$desktop"
        uv pip install --python "$backend_python" 'selenium>=4.30,<5'
        build_flags=(--no-bundle)
        rust_test_flags=()
        if [[ -f src-tauri/Cargo.lock ]]; then
            build_flags+=(-- --locked)
            rust_test_flags+=(--locked)
        fi
        CARGO_TARGET_DIR="$cargo_target" cargo test "${rust_test_flags[@]}" --manifest-path src-tauri/Cargo.toml --all-targets
        CARGO_TARGET_DIR="$cargo_target" npm run tauri -- build "${build_flags[@]}"
        xvfb-run -a "$backend_python" smoke_native.py "$cargo_target/release/nexus-desktop"
    )
else
    printf '\nNative Tauri smoke test: not run (use --native).\n'
fi

git -C "$repo_root" diff --exit-code HEAD -- "${lockfiles[@]}"
printf 'Real Ollama, NVIDIA and target hardware measurements: not covered.\n'
printf 'Selected Foundation checks passed.\n'
