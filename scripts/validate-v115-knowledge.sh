#!/usr/bin/env bash
# Focused, offline validation. Does not install packages, update services or deploy.
set -euo pipefail

if [[ $# != 1 || ! $1 =~ ^[0-9a-f]{40}$ ]]; then
    printf 'Usage: bash %s EXPECTED_COMMIT_SHA\n' "$0" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
expected="$1"
actual="$(git -C "$root" rev-parse HEAD)"
if [[ "$actual" != "$expected" ]]; then
    printf 'Candidate mismatch: expected %s, found %s\n' "$expected" "$actual" >&2
    exit 1
fi
git -C "$root" diff --quiet HEAD -- || {
    printf 'Tracked files differ from candidate; use a clean isolated worktree.\n' >&2
    exit 1
}
backend="$root/apps/backend"
python_bin="${NEXUS_VALIDATION_PYTHON:-$backend/.venv/bin/python}"
if [[ "$python_bin" != /* || ! -x "$python_bin" ]]; then
    printf 'Supply an absolute executable Python 3.12 path via NEXUS_VALIDATION_PYTHON.\n' >&2
    exit 1
fi
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1
"$python_bin" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else "Python 3.12 required for this validation gate")'
printf 'Candidate: %s\n' "$actual"
"$python_bin" --version
cd "$backend"
tests=(
    tests/test_temporal_context.py
    tests/test_approved_knowledge_chat.py
    tests/test_release_knowledge.py
    tests/test_knowledge_review.py
    tests/test_knowledge_retrieval.py
    tests/test_release_conflicts.py
    tests/test_research_discovery.py
    tests/test_research_providers.py
    tests/test_research_comparison.py
    tests/test_knowledge_scheduler.py
    tests/test_learning.py
    tests/test_guardian.py
    tests/test_research.py
    tests/test_intelligence.py
    tests/test_chat_session.py
    tests/test_compatible_workflows.py
    tests/test_http_integration.py
)
for test_path in "${tests[@]}"; do
    [[ -f "$test_path" ]] || { printf 'Missing test: %s\n' "$test_path" >&2; exit 1; }
done
"$python_bin" -m pytest -p no:cacheprovider -q "${tests[@]}"
git -C "$root" diff --quiet HEAD --
printf 'Focused v115 backend gate passed. Full regression, desktop/native, real Ollama and external source checks remain separate.\n'
