#!/usr/bin/env python3
"""Explicit operator-only managed update controller; no autonomous installs."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import stat
import sys

HERE = Path(__file__).resolve().parent
# The controller must be run from an independent, reviewed controller checkout,
# not from the candidate release tree or an untrusted current pointer.
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "apps/backend")]

import managed_services as services
from managed_runtime import ManagedRuntime, approved_release, isolated_probe
from stage_release import _read_private, verify_report, _sync, strict_evidence_json
from update_settings import config_dir, read_mode
from nexus.guardian import Decision, Policy
from nexus.guardian_storage import open_guardian
from nexus.local_update_install import Installer, ACTION
from nexus.local_update_guardian import scope
from nexus.local_update_journal import UpdateJournal
from nexus.local_update_policy import Candidate, Evidence, REQUIRED_CHECKS, UpdateMode
from nexus.local_update_release import selected
from nexus.local_update_state import inventory, state_root, bootstrap_state


def controller_guardian(security):
    return open_guardian(security, Policy(approval_required=frozenset({ACTION})))


def verify_installed_file(path, reviewed):
    """Only canonical, owner-controlled, single-link installed definitions."""
    if path.resolve(strict=True) != path:
        raise PermissionError("Noncanonical installed helper or unit")
    expected = reviewed.read_bytes()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(stream.fileno())
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                or meta.st_mode & 0o022 or meta.st_nlink != 1
                or meta.st_size != len(expected)):
            raise PermissionError("Unsafe installed helper or unit: " + path.name)
        raw = stream.read(len(expected) + 1)
        after = os.fstat(stream.fileno())
        current = path.lstat()
        if ((meta.st_dev, meta.st_ino, meta.st_mtime_ns, meta.st_ctime_ns)
                != (after.st_dev, after.st_ino, after.st_mtime_ns, after.st_ctime_ns)
                or (after.st_dev, after.st_ino) != (current.st_dev, current.st_ino)
                or raw != expected):
            raise PermissionError("Installed definition differs from reviewed source: " + path.name)


def check_units():
    """Refuse unexpected unit definitions or stale installed launch helpers."""
    home = Path.home()
    installed = home / ".local/lib/nexus-local-ci"
    for name in ("launch-managed.py", "managed_services.py", "release_integrity.py"):
        verify_installed_file(installed / name, HERE / name)
    for unit in (services.BACKEND, services.DESKTOP):
        result = subprocess.run(["/usr/bin/systemctl", "--user", "show", unit,
            "--property=FragmentPath,DropInPaths,LoadState,NeedDaemonReload"],
            capture_output=True, text=True, check=True, timeout=15)
        fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        fragment = home / ".config/systemd/user" / unit
        if (fields.get("LoadState") != "loaded" or fields.get("FragmentPath") != str(fragment)
                or fields.get("DropInPaths") or fields.get("NeedDaemonReload") != "no"):
            raise PermissionError("Unexpected managed unit: " + unit)
        verify_installed_file(fragment, HERE / unit)
    environment = subprocess.run(["/usr/bin/systemctl", "--user", "show-environment"],
                                 capture_output=True, text=True, check=True, timeout=15)
    env = dict(line.split("=", 1) for line in environment.stdout.splitlines() if "=" in line)
    if env.get("XDG_DATA_HOME") not in (None, "", str(home / ".local/share")):
        raise PermissionError("Custom systemd XDG_DATA_HOME not supported by this controller")


def verify_staged(root, candidate, report, *, report_sha256, executor_sha256,
                  seed_sha256, artifact_sha256, reviewed):
    if reviewed is not True:
        raise PermissionError("Explicit code and security review required")
    expected = verify_report(report, base=candidate.base_sha, head=candidate.head_sha,
        report_sha256=report_sha256, executor_sha256=executor_sha256,
        seed_sha256=seed_sha256, artifact_sha256=artifact_sha256)
    release, digest = approved_release(root, candidate.head_sha)
    receipt = strict_evidence_json(_read_private(root / "approvals" / (candidate.head_sha + ".json"), 16384))
    required = dict(expected, artifact_sha256=artifact_sha256, release_sha256=digest,
                    review="explicit_local_operator", activation_allowed=False)
    if (not isinstance(receipt, dict) or receipt.keys() != required.keys()
            or any(type(receipt[key]) is not type(value) or receipt[key] != value
                   for key, value in required.items())):
        raise PermissionError("Staged receipt does not match report and release")
    return release, digest


def evidence_for(root, candidate, report, **options):
    if selected(root) != candidate.base_sha:
        raise PermissionError("Stale installation base")
    approved_release(root, candidate.base_sha)
    verify_staged(root, candidate, report, **options)
    if os.path.lexists(root / "state" / candidate.head_sha):
        raise FileExistsError("Candidate state already exists; preserve it for manual review")
    inventory(state_root(root, candidate.base_sha))
    # backup/rollback_ready mean prerequisites only; Installer still requires
    # the real verified snapshot, restored-state probe and previous release.
    return Evidence(candidate, REQUIRED_CHECKS)



def bootstrap_reviewed(root, security, guardian, journal, candidate, report,
                       *, source_state, config_paths=(), **review):
    """Prepare a first managed selection; no service startup or implicit resume."""
    with services.lifecycle_lock(root):
        if any(os.path.lexists(root / name) for name in ("current", "pending-install.json")):
            raise FileExistsError("Managed selection or pending transaction already exists")
        for unit in (services.BACKEND, services.DESKTOP):
            services.require_inactive(unit)
        generation = guardian.stop_generation()
        epoch = guardian.epoch

        def check():
            with guardian.lock:
                if (guardian.status()["stopped"] or guardian.stop_generation() != generation
                        or guardian.epoch != epoch
                        or guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED
                        or services.security_generation(security) != generation):
                    raise PermissionError("Bootstrap authorization revoked")

        check()
        release, digest = verify_staged(root, candidate, report, **review)
        token = guardian.approve(ACTION, scope(candidate))
        guardian.require(ACTION, scope=scope(candidate), approval=token)
        check()
        journal.record(candidate, "approved", "user")
        try:
            result = bootstrap_state(root, source_state, candidate.head_sha,
                                     config_paths=tuple(config_paths))
            journal.record(candidate, "backup_created", "nexus")
            check()
            isolated_probe(root, release, result["state"], candidate.head_sha, check)
            from release_integrity import verify_release
            verify_release(release, digest)
            check()
            if os.path.lexists(root / "pending-install.json"):
                raise RuntimeError("Installation recovery required")
            # No replacement or service startup. On failure preserve any
            # prepared state/backup for diagnosis instead of silently adopting it.
            (root / "current").symlink_to("releases/" + candidate.head_sha)
            _sync(root)
        except Exception:
            journal.record(candidate, "blocked", "nexus")
            raise
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "recover", "inventory", "bootstrap"))
    parser.add_argument("--base")
    parser.add_argument("--head")
    parser.add_argument("--report", type=Path)
    for name in ("report-sha256", "executor-sha256", "seed-sha256", "artifact-sha256"):
        parser.add_argument("--" + name)
    parser.add_argument("--config-file", action="append", default=[])
    parser.add_argument("--backend-only", action="store_true")
    parser.add_argument("--confirm-install", action="store_true")
    parser.add_argument("--confirm-code-security-review", action="store_true")
    parser.add_argument("--confirm-recovery", action="store_true")
    parser.add_argument("--source-state", type=Path)
    parser.add_argument("--confirm-quiesced-bootstrap", action="store_true")
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error("Rootless operation required")
    os.umask(0o077)
    # Fixed managed installation; no arbitrary root or systemd unit arguments.
    data = Path.home() / ".local/share/nexus"
    root, security = data / "managed", data / "security"
    services.private(root, True)
    if args.action == "inventory":
        with services.lifecycle_lock(root):
            sha = selected(root)
            files, dirs = inventory(state_root(root, sha))
            print(json.dumps({"release": sha, "review_files": sorted(files)}, indent=2))
        return
    if args.action in ("install", "bootstrap"):
        if not (args.confirm_install and args.confirm_code_security_review
                and all((args.base, args.head, args.report, args.report_sha256,
                         args.executor_sha256, args.seed_sha256, args.artifact_sha256))):
            parser.error("Exact candidate, evidence hashes and explicit approvals required")
        if args.action == "bootstrap" and not (args.source_state and args.confirm_quiesced_bootstrap):
            parser.error("Independent reviewed state and explicit quiescence confirmation required")
        mode = UpdateMode(read_mode(config_dir()))
        if mode not in (UpdateMode.MANUAL, UpdateMode.SUPERVISED):
            raise PermissionError("Requested mode cannot install")
    elif not args.confirm_recovery:
        parser.error("Explicit recovery confirmation required")
    check_units()
    guardian = controller_guardian(security)
    journal_dir = Path.home() / ".local/state/nexus-local-ci"
    services.private(journal_dir, True)
    journal_path = journal_dir / "events.db"
    if os.path.lexists(journal_path):
        services.private(journal_path)
    journal = UpdateJournal(journal_path)
    if args.action == "recover":
        runtime = ManagedRuntime(root, security, guardian=guardian, desktop=not args.backend_only,
                                 recovery_generation=guardian.stop_generation())
        recovered = Installer(root, guardian, runtime, journal).recover_interrupted()
        print("Recovery:", "completed" if recovered else "no pending transaction")
        return
    candidate = Candidate(args.base, args.head)
    if args.action == "bootstrap":
        bootstrap_reviewed(root, security, guardian, journal, candidate, args.report,
            source_state=args.source_state, config_paths=args.config_file,
            report_sha256=args.report_sha256, executor_sha256=args.executor_sha256,
            seed_sha256=args.seed_sha256, artifact_sha256=args.artifact_sha256,
            reviewed=args.confirm_code_security_review)
        print("MANAGED BOOTSTRAP: PASS (services remain stopped)")
        return
    evidence = evidence_for(root, candidate, args.report,
        report_sha256=args.report_sha256, executor_sha256=args.executor_sha256,
        seed_sha256=args.seed_sha256, artifact_sha256=args.artifact_sha256,
        reviewed=args.confirm_code_security_review)
    runtime = ManagedRuntime(root, security, guardian=guardian, config_paths=args.config_file,
                             desktop=not args.backend_only)
    approval = guardian.approve(ACTION, scope(candidate))
    journal.record(candidate, "approved", "user")
    Installer(root, guardian, runtime, journal).install(candidate, evidence, approval, mode=mode)
    print("MANAGED INSTALL: PASS", candidate.head_sha)


if __name__ == "__main__":
    main()
