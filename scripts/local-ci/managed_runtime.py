"""Concrete trusted installer adapter. Never import a candidate on the host."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import uuid

import managed_services as services
from release_integrity import verify_release
from stage_release import _read_private
from nexus.guardian import Decision
from nexus.local_update_install import ACTION
from nexus.local_update_release import selected
from nexus.local_update_state import DATABASE, inventory, prepare_state, state_root
from nexus.database_backup import copy_database

HERE = Path(__file__).resolve().parent


def approved_release(root, sha):
    import re
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid release identity")
    release = services.private(services.private(root / "releases", True) / sha, True)
    if _read_private(release / "approved-release", 64) != (sha + "\n").encode("ascii"):
        raise PermissionError("Release approval mismatch")
    if _read_private(release / "release-format", 64) != b"nexus-local-release-v1\n":
        raise ValueError("Managed installation requires portable release format")
    expected = _read_private(services.private(root / "approvals", True) / (sha + ".sha256"), 66).decode("ascii").strip()
    verify_release(release, expected)
    return release, expected


def isolated_probe(root, release, state, sha, check):
    # Probe the actual restored schema on an independent copy; never mount
    # the live Guardian, the real state directory, or a user session socket.
    spec = importlib.util.spec_from_file_location("sandbox_check", HERE / "sandbox-check.py")
    sandbox = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sandbox)
    inventory(state)
    with tempfile.TemporaryDirectory(prefix=".activation-probe-", dir=root) as temp:
        work = Path(temp)
        data = work / "data"
        # The packaged probe consumes only the database; do not mount Vault,
        # preferences, credentials or other private configuration in the guest.
        (data / DATABASE).parent.mkdir(mode=0o700, parents=True)
        check()
        copy_database(state / DATABASE, data / DATABASE)
        check()
        home = work / "home"
        home.mkdir(mode=0o700)
        config = sandbox.write_guest_config(work / "etc")
        command = sandbox.sandbox_prefix(shutil.which("bwrap"), run_home=home, config_dir=config) + [
            "--ro-bind", str(release), "/release",
            "--bind", str(data), "/data",
            "--ro-bind", str(HERE / "package-health.py"), "/probe.py",
            "--chdir", "/release", "--", "/usr/bin/python3", "-I", "-B",
            "/probe.py", sha, "--restored-state",
        ]
        unit = "nexus-activation-probe-" + uuid.uuid4().hex + ".service"
        check()
        try:
            subprocess.run(["/usr/bin/systemd-run", "--user",
                "--unit=" + unit, "--property=Type=exec", "--property=RemainAfterExit=yes",
                "--property=KillMode=control-group",
                "--property=RuntimeMaxSec=90", "--property=TimeoutStopSec=5s",
                "--property=MemoryMax=4G", "--property=CPUQuota=200%",
                "--property=TasksMax=128", "--property=NoNewPrivileges=yes",
                "--property=LimitCORE=0", "--property=LimitFSIZE=1G",
                "--property=LimitNOFILE=1024", "--property=UMask=0077",
                "--property=StandardOutput=journal", "--property=StandardError=journal",
                "--", *command], check=True, timeout=30, stdin=subprocess.DEVNULL)
            deadline = time.monotonic() + 110
            while True:
                check()
                result = subprocess.run(["/usr/bin/systemctl", "--user", "show", unit,
                    "--property=ActiveState,SubState,Result,ExecMainStatus"],
                    check=True, capture_output=True, text=True, timeout=10)
                fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
                if fields.get("ActiveState") == "active" and fields.get("SubState") == "exited":
                    if fields.get("Result") == "success" and fields.get("ExecMainStatus") == "0":
                        check()
                        return
                    raise RuntimeError("Isolated restored-state health check failed")
                if fields.get("ActiveState") not in {"active", "activating", "reloading"}:
                    raise RuntimeError("Isolated restored-state health check failed")
                if time.monotonic() >= deadline:
                    raise TimeoutError("Activation probe deadline exceeded")
                time.sleep(0.2)
        except BaseException:
            # Retain bounded diagnostics from the isolated probe, without
            # dumping data files or credentials.
            try:
                subprocess.run(["/usr/bin/journalctl", "--user-unit", unit,
                                "--no-pager", "-o", "cat", "-n", "40"],
                               check=False, timeout=10, stdin=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                pass
            raise
        finally:
            # The same retained transient-unit pattern as the CI supervisor.
            subprocess.run(["/usr/bin/systemctl", "--user", "stop", unit],
                           check=True, timeout=20, stdin=subprocess.DEVNULL)



class ManagedRuntime:
    """Only invoked under Installer's lifecycle lock by the trusted controller."""
    def __init__(self, root, security, *, guardian, config_paths=(), desktop=True, recovery_generation=None):
        self.root = services.private(Path(root).absolute(), True)
        self.security = services.private(Path(security).absolute(), True)
        if (self.root.resolve() != self.root or self.security.resolve() != self.security
                or self.root.name != 'managed' or self.security != self.root.parent / 'security'):
            raise ValueError("Independent canonical managed/security roots required")
        if not guardian.shared_control or guardian.path != self.security / 'guardian.db':
            raise PermissionError('Independent matching Guardian required')
        self.guardian = guardian
        self.epoch = guardian.epoch
        self.generation = guardian.stop_generation()
        if recovery_generation is None:
            self.check()
        elif recovery_generation != self.generation:
            raise PermissionError('Recovery generation changed')
        self.config_paths = tuple(config_paths)
        self.desktop = desktop
        self.checked = None

    def check(self):
        with self.guardian.lock:
            if (self.guardian.status()['stopped'] or self.guardian.stop_generation() != self.generation
                    or self.guardian.epoch != self.epoch
                    or self.guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED
                    or services.security_generation(self.security) != self.generation):
                raise PermissionError("Installation authorization revoked")

    def stop(self, sha):
        # Stop both published services; never kill an unrelated process or port.
        self.checked = None
        services.stop()
        for unit in (services.BACKEND, services.DESKTOP):
            services.require_inactive(unit)

    def prepare(self, candidate):
        self.check()
        for unit in (services.BACKEND, services.DESKTOP):
            services.require_inactive(unit)
        approved_release(self.root, candidate.base_sha)
        approved_release(self.root, candidate.head_sha)
        prepare_state(self.root, candidate, config_paths=self.config_paths)
        self.check()

    def start(self, sha):
        self.check()
        if selected(self.root) != sha:
            raise ValueError("Unexpected probe release")
        for unit in (services.BACKEND, services.DESKTOP):
            services.require_inactive(unit)
        release, digest = approved_release(self.root, sha)
        isolated_probe(self.root, release, state_root(self.root, sha), sha, self.check)
        verify_release(release, digest)
        self.check()
        self.checked = (sha, digest)

    def healthy(self, sha):
        self.check()
        return self.checked is not None and self.checked[0] == sha

    def publish(self, sha):
        self.check()
        if selected(self.root) != sha or self.checked is None or self.checked[0] != sha:
            raise PermissionError("Unverified publication")
        _, digest = approved_release(self.root, sha)
        if digest != self.checked[1]:
            raise PermissionError("Release changed after health check")
        # Installer already owns the lock. Never recursively acquire it.
        services.start_locked(self.root, self.security, desktop=self.desktop,
                              expected_generation=self.generation, expected_sha=sha)
        self.check()
