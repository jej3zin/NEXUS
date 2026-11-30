"""Compose fixed checks and private artifacts within a trusted startup session.

Inputs are separately provisioned by a maintainer, not by an agent. Directory
separation is not proof of snapshot identity, sandbox containment or clean tests.
"""
from pathlib import Path

from nexus.selfdev_startup_artifacts import StartupArtifacts, WRITE_ACTION
from nexus.selfdev_startup_runner import ACTION
from nexus.selfdev_validation_plan import CHECKS, aggregate_worker_results
from nexus.selfdev_validation_worker import ACTION as WORKER_ACTION, run_check_report


def _canonical(path):
    path = Path(path)
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_dir() or path == Path('/'):
        raise ValueError("Expected canonical validation directory")
    return path


def prepare_workspaces(rootfs, workspaces, storage):
    if not isinstance(workspaces, dict) or set(workspaces) != {check.name for check in CHECKS}:
        raise ValueError("A separate workspace for every fixed check is required")
    rootfs = _canonical(rootfs)
    directories = {name: _canonical(path) for name, path in workspaces.items()}
    paths = [rootfs, _canonical(storage), *directories.values()]
    for i, path in enumerate(paths):
        if any(path == other or path in other.parents or other in path.parents for other in paths[:i]):
            raise ValueError("Validation directories must not overlap")
    return rootfs, directories


def fullstack_checks(journal, guard, session, revision, *, rootfs, workspaces,
                     check_storage, cancelled):
    """Create category callbacks; persist each report before counting its result."""
    artifacts = StartupArtifacts(journal, guard, check_storage=check_storage)
    stopped = False
    initialized = False

    def category(name):
        nonlocal stopped, initialized
        results = {}
        for check in CHECKS:
            if check.category != name:
                continue
            if stopped or cancelled():
                break
            try:
                guard.require(ACTION)
                guard.require(WORKER_ACTION)
                guard.require(WRITE_ACTION)
                if not initialized:
                    artifacts.initialize()
                    initialized = True
                report = run_check_report(check.name, rootfs=rootfs,
                                          workspace=workspaces[check.name],
                                          guardian=guard, cancelled=cancelled)
                artifacts.record(session, revision, check.name, report)
            except Exception:
                # A missing durable report cannot contribute a passing result.
                stopped = True
                break
            results[check.name] = report.outcome
            if report.outcome == 'cancelled':
                stopped = True
                break
        return aggregate_worker_results(results)[name]

    return {name: lambda name=name: category(name) for name in ('backend', 'frontend', 'desktop')}
