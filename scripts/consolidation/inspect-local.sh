#!/usr/bin/env bash
# Read-only environment inventory for the v1.x consolidation gate.
set -euo pipefail
repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo_root"
printf 'Candidate commit\n'
git rev-parse HEAD
printf '\nCheckout changes\n'
git status --short
printf '\nOperating system\n'
uname -srmo
if [[ -f /etc/os-release ]]; then cat /etc/os-release; fi
printf '\nGraphical session\n%s\n' "${XDG_SESSION_TYPE:-unknown}"
printf '\nMemory\n'
free -h
printf '\nDisk space and inodes\n'
df -h . /tmp "${TMPDIR:-/tmp}"
df -i . /tmp "${TMPDIR:-/tmp}"
printf '\nTool versions\n'
for tool in python3 uv node npm cargo rustc; do
    if command -v "$tool" >/dev/null; then "$tool" --version || true; else printf '%s unavailable\n' "$tool"; fi
done
for tool in tauri-driver WebKitWebDriver; do
    if command -v "$tool" >/dev/null; then printf '%s: %s (version flag not supported)\n' "$tool" "$(command -v "$tool")"; else printf '%s unavailable\n' "$tool"; fi
done
if command -v pkg-config >/dev/null; then pkg-config --modversion gtk+-3.0 webkit2gtk-4.1 || true; fi
printf '\nOllama local catalog\n'
if command -v ollama >/dev/null; then
    OLLAMA_HOST=http://127.0.0.1:11434 timeout 15s ollama list || true
else
    printf 'Ollama unavailable\n'
fi
printf '\nNVIDIA capacity\n'
if command -v nvidia-smi >/dev/null; then
    timeout 10s nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv || true
fi
