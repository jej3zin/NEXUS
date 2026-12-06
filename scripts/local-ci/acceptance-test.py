#!/usr/bin/env python3
"""Explicit native acceptance of the local CI supervisor, using test-only Guardian."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TRUSTED = (
    "scripts/local-ci/acceptance-test.py",
    "scripts/local-ci/validate-candidate.py",
    "scripts/local-ci/validation-plan.py",
    "scripts/local-ci/sandbox-check.py",
    "scripts/local-ci/offline-bundle.py",
    "scripts/local-ci/export_release.py",
    "scripts/local-ci/package-health.py",
    "scripts/local-ci/release_integrity.py",
    "apps/backend/nexus/__init__.py",
    "apps/backend/nexus/guardian.py",
    "apps/backend/nexus/schema_objects.py",
    "apps/backend/nexus/local_update_guardian.py",
    "apps/backend/nexus/local_update_policy.py",
    "apps/backend/nexus/local_update_supervisor.py",
)


def private(path):
    meta = path.lstat()
    if (not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid()
            or meta.st_mode & 0o077):
        raise PermissionError("Expected private directory: " + str(path))


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null",
         "-c", "core.fsmonitor=false", *args],
        check=True, capture_output=True, timeout=30).stdout


def report_for_unit(reports, units):
    """Ignore unrelated concurrent runs; require our exact managed invocation."""
    if len(units) != 1 or not re.fullmatch(r"nexus-validation-[0-9a-f]{32}\.service", units[0]):
        raise ValueError("Expected one managed validation unit")
    path = reports / ("report-" + units[0].removesuffix(".service") + ".json")
    if not os.path.lexists(path):
        raise FileNotFoundError("Expected report for managed validation unit")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--confirm-test", action="store_true")
    parser.add_argument("--export-release", action="store_true")
    args = parser.parse_args()
    if not args.confirm_test or os.getuid() == 0:
        parser.error("Explicit normal-user test confirmation required")
    if not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (args.base, args.head)):
        parser.error("Exact commit SHA required")
    if args.base == args.head:
        parser.error("Candidate must differ from base")
    repo = args.repo.resolve(strict=True)
    git(repo, "merge-base", "--is-ancestor", args.base, args.head)
    for relative in TRUSTED:
        file = ROOT / relative
        if (not stat.S_ISREG(file.lstat().st_mode)
                or file.read_bytes() != git(repo, "show", args.head + ":" + relative)):
            raise ValueError("Trusted controller mismatch: " + relative)
    state = args.state.absolute()
    private(state)
    private(state / "offline-bundle")
    reports = state / "acceptance-reports"
    reports.mkdir(mode=0o700, exist_ok=True)
    private(reports)
    # Test-only security state; never use or change the installed Guardian.
    sys.path.insert(0, str(ROOT / "apps/backend"))
    from nexus.guardian import Policy, RuntimeGuardian
    from nexus.local_update_guardian import ACTION, CONSUMER, scope
    from nexus.local_update_policy import Candidate
    from nexus.local_update_supervisor import supervise_unit

    print("COMMIT:", args.head, flush=True)
    print("BASE:", args.base, flush=True)
    print("MODE: disposable Guardian; no deployment or integration", flush=True)
    units = []
    def remember_unit(unit):
        units.append(unit)
        print("UNIT:", unit, flush=True)

    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix=".test-guardian-", dir=state) as directory:
        path = Path(directory) / "guardian.db"
        policy = Policy(allowed=frozenset({"guardian.stop", "guardian.resume"}),
                        approval_required=frozenset({ACTION}))
        RuntimeGuardian(path, policy)
        path.chmod(0o600)
        guardian = RuntimeGuardian(path, policy, shared_control=True)
        candidate = Candidate(args.base, args.head)
        approval = guardian.approve(ACTION, scope(candidate), consumer=CONSUMER)
        command = (sys.executable, str(ROOT / "scripts/local-ci/validate-candidate.py"),
                   "--repo", str(repo), "--base", args.base, "--head", args.head,
                   "--report-dir", str(reports))
        if args.export_release:
            command += ("--export-release",)
        try:
            code = supervise_unit(guardian, candidate, approval, command,
                                  on_unit=remember_unit)
        finally:
            for unit in units:
                try:
                    logs = subprocess.run(["journalctl", "--user-unit", unit,
                                           "--no-pager", "-o", "cat"],
                                          check=False, timeout=60)
                    if logs.returncode:
                        print("Journal unavailable:", unit, flush=True)
                except (OSError, subprocess.SubprocessError):
                    print("Journal unavailable:", unit, flush=True)
            print("GUARDIAN AUDIT:", json.dumps(guardian.audit()), flush=True)
    try:
        report_path = report_for_unit(reports, units)
    except (ValueError, FileNotFoundError) as exc:
        print(str(exc) + "; acceptance blocked", flush=True)
        return 1
    from hashlib import sha256
    from datetime import datetime, timezone
    meta = report_path.lstat()
    if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
            or meta.st_mode & 0o077 or meta.st_nlink != 1 or meta.st_size > 262144):
        raise PermissionError("Unsafe acceptance report")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate report field")
            result[key] = value
        return result
    report = json.loads(report_path.read_text(), object_pairs_hook=unique)
    if not isinstance(report, dict):
        raise ValueError("Invalid acceptance report")
    checked = datetime.fromisoformat(report["checked_at"])
    if checked.tzinfo is None or not 0 <= (datetime.now(timezone.utc)-checked).total_seconds() <= 300:
        raise ValueError("Stale acceptance report")
    print("REPORT:", report_path, flush=True)
    print(json.dumps(report, indent=2), flush=True)
    from importlib.util import spec_from_file_location, module_from_spec
    spec = spec_from_file_location("validation_plan", ROOT / "scripts/local-ci/validation-plan.py")
    plan = module_from_spec(spec)
    spec.loader.exec_module(plan)
    expected = [{"name": name, "argv": list(argv), "exit_code": 0}
                for name, _, argv in plan.CHECKS]
    accepted = (code == 0 and len(units) == 1 and report.get("service_unit") == units[0]
                and report.get("executor_sha256") == sha256((ROOT / "scripts/local-ci/validate-candidate.py").read_bytes()).hexdigest()
                and report.get("base_sha") == args.base
                and report.get("head_sha") == args.head
                and report.get("state") == "checks_completed"
                and report.get("results") == expected
                and report.get("integration_allowed") is False)
    if accepted and args.export_release:
        artifact = report.get("artifact")
        accepted = (isinstance(artifact, dict) and artifact.get("format") == "nexus-local-release-v1"
                    and artifact.get("packaged_health") is True
                    and isinstance(artifact.get("name"), str)
                    and re.fullmatch(args.head + r"-[0-9a-f]{32}", artifact["name"]) is not None
                    and isinstance(artifact.get("sha256"), str))
        if accepted:
            spec = spec_from_file_location("release_integrity", ROOT / "scripts/local-ci/release_integrity.py")
            integrity = module_from_spec(spec)
            spec.loader.exec_module(integrity)
            integrity.verify_release(reports / "artifacts" / artifact["name"], artifact["sha256"])
    print("LOCAL CI ACCEPTANCE:", "PASS" if accepted else "BLOCKED", flush=True)
    return 0 if accepted else 1


if __name__ == "__main__":
    raise SystemExit(main())
