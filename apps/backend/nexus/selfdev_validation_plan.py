"""Fixed Foundation checks for an independently provisioned offline worker.

This module only describes commands. It cannot execute them or attest isolation.
Paths are relative to the worker's disposable repository snapshot.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Check:
    name: str
    category: str
    cwd: str
    argv: tuple[str, ...]
    timeout_seconds: int


CHECKS = (
    Check("python-tests", "backend", "apps/backend",
          (".venv/bin/python", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"), 300),
    Check("typescript", "frontend", "apps/desktop",
          ("node_modules/.bin/tsc", "--noEmit"), 120),
    Check("vitest", "frontend", "apps/desktop",
          ("node_modules/.bin/vitest", "run"), 300),
    Check("vite-build", "frontend", "apps/desktop",
          ("node_modules/.bin/vite", "build"), 180),
    Check("rust-check", "desktop", "apps/desktop/src-tauri",
          ("cargo", "check", "--locked", "--offline"), 600),
    Check("rust-tests", "desktop", "apps/desktop/src-tauri",
          ("cargo", "test", "--locked", "--offline"), 600),
)


def aggregate_worker_results(results):
    """Summarize trusted worker outcomes; absent checks are never a pass.

    A caller must separately verify the worker identity, snapshot and evidence.
    No native smoke, API integration, integrity or security pass is inferred.
    """
    names = {check.name for check in CHECKS}
    allowed = {"passed", "failed", "unavailable", "timeout", "cancelled"}
    if not isinstance(results, dict) or any(
        name not in names or not isinstance(value, str) or value not in allowed
        for name, value in results.items()
    ):
        raise ValueError("Invalid worker results")
    summary = {}
    for category in ("backend", "frontend", "desktop"):
        values = [results.get(check.name, "unavailable") for check in CHECKS
                  if check.category == category]
        summary[category] = ("failed" if any(v in {"failed", "timeout"} for v in values)
                             else "passed" if all(v == "passed" for v in values)
                             else "unavailable")
    return summary
