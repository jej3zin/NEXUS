"""Read-only Git operations through the offline sandbox."""
from nexus.developer_sandbox import run_task

def inspect(workspace, root, operation, guardian, confirmed):
    tasks = {"status": "git-status", "branches": "git-branches",
             "commits": "git-log", "diff": "git-diff"}
    if operation not in tasks:
        raise ValueError("Unsupported Git operation")
    return run_task(workspace, root, tasks[operation], guardian, confirmed)
