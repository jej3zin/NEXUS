"""Compose fixed checks and private artifacts within a trusted startup session.

Inputs are separately provisioned by a maintainer, not by an agent. Directory
separation is not proof of snapshot identity, sandbox containment or clean tests.
"""
from pathlib import Path

from nexus.selfdev_startup_artifacts import StartupArtifacts, WRITE_ACTION, _validate
from nexus.selfdev_startup_integrity import inspect_manifest
from nexus.selfdev_process import ProcessReport
from nexus.selfdev_startup_runner import ACTION
from nexus.selfdev_validation_plan import CHECKS, aggregate_worker_results
from nexus.selfdev_workspace_scope import verify_workspace_scope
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
                     check_storage, cancelled, manifest, verify_dependencies):
    """Verify each workspace and preserve negative outcomes even if evidence fails."""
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
                inspection = inspect_manifest(workspaces[check.name], manifest)
                if inspection['mismatched']:
                    report = ProcessReport('failed', output=b'Workspace source digest mismatch')
                elif not inspection['all_listed_files_match']:
                    report = ProcessReport('unavailable', output=b'Workspace source unavailable')
                else:
                    guard.require(ACTION)
                    guard.require(WORKER_ACTION)
                    guard.require(WRITE_ACTION)
                    if cancelled():
                        stopped = True
                        break
                    def authorize_dependencies():
                        guard.require(ACTION)
                        guard.require(WORKER_ACTION)
                        if cancelled():
                            raise PermissionError("Validation cancelled")
                    try:
                        verify_workspace_scope(workspaces[check.name], check.category, manifest,
                                               authorize=authorize_dependencies)
                        verify_dependencies(check, authorize_dependencies)
                        verify_workspace_scope(workspaces[check.name], check.category, manifest,
                                               authorize=authorize_dependencies)
                        if not inspect_manifest(workspaces[check.name], manifest)['all_listed_files_match']:
                            raise ValueError("Source changed during dependency verification")
                    except (OSError, ValueError):
                        report = ProcessReport("unavailable", output=b"Dependency inventory or workspace scope unavailable or mismatched")
                        stopped = True
                    else:
                        report = run_check_report(check.name, rootfs=rootfs,
                                                  workspace=workspaces[check.name],
                                                  guardian=guard, cancelled=cancelled)
                _validate(check.name, report)
                # Retain a valid negative outcome, but never count an unrecorded pass.
                if report.outcome in ('failed', 'timeout'):
                    results[check.name] = report.outcome
                guard.require(ACTION)
                guard.require(WORKER_ACTION)
                artifacts.record(session, revision, check.name, report)
            except Exception:
                # A missing durable report cannot contribute a passing result.
                stopped = True
                break
            results[check.name] = report.outcome
            if report.outcome == 'cancelled' or not inspection['all_listed_files_match']:
                stopped = True
                break
        return aggregate_worker_results(results)[name]

    return {name: lambda name=name: category(name) for name in ('backend', 'frontend', 'desktop')}
