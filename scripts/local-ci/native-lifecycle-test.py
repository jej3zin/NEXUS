#!/usr/bin/env python3
"""Native lifecycle test using two real exported packages and private fixtures.

Publication uses a real transient backend service in an isolated network
namespace and a private Unix socket, not the production TCP port or units.
No real user data, Guardian, or installed service is accessed.
"""
import argparse
from contextlib import closing, contextmanager
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "apps/backend")]
import managed_services as services
import managed_runtime as runtime_module
from stage_release import stage_release, _read_private
from nexus.guardian import Policy
from nexus.guardian_storage import provision_guardian
from nexus.local_update_guardian import scope
from nexus.local_update_install import Installer, ACTION
from nexus.local_update_journal import UpdateJournal
from nexus.local_update_policy import Candidate
from nexus.local_update_release import selected, switch_release
from nexus.local_update_state import DATABASE, inventory, state_root
from nexus.schema import initialize_schema
from nexus.memory import MemoryStore

NOTE = "nexus/foundation/Vault/fixture.md"
MEMORY = "native lifecycle synthetic memory"
FIXTURE_STATE_FILES = frozenset({
    NOTE,
    "nexus/foundation/developer-startup.json",
    "nexus/foundation/operational-history.json",
})


def reviewed_fixture_paths(state):
    """Review only the known synthetic fixture files, never production state."""
    files, _ = inventory(state)
    unexpected = files - FIXTURE_STATE_FILES
    if unexpected or NOTE not in files:
        raise ValueError("Unexpected synthetic fixture inventory: " +
                         json.dumps(sorted(files), ensure_ascii=True))
    print("REVIEWED SYNTHETIC STATE:", json.dumps(sorted(files)), flush=True)
    return tuple(sorted(files))


def fixture_resource_sample(unit):
    """Best-effort read-only counters while the transient cgroup still exists."""
    try:
        result = subprocess.run(["/usr/bin/systemctl", "--user", "show", unit,
                                 "--property=ControlGroup", "--value"],
                                capture_output=True, text=True, timeout=5)
        relative = result.stdout.strip()
        if result.returncode or not relative.startswith("/"):
            return {}
        base = Path("/sys/fs/cgroup").resolve(strict=True)
        group = (base / relative.lstrip("/")).resolve(strict=True)
        if group == base or not group.is_relative_to(base):
            return {}
        sample = {}
        for name in ("pids.current", "pids.max", "pids.peak", "pids.events",
                     "memory.current", "memory.peak", "memory.events"):
            try:
                sample[name] = (group / name).read_text()[:1024].strip()
            except OSError:
                pass
        return sample
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return {}



def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# A real private session bus, without discovery or automatic activation of
# installed desktop services. This headless IPC fixture needs neither portals
# nor accessibility daemons, and cannot use host FUSE/PipeWire.
DESKTOP_BUS_CONFIG = """<busconfig>
  <type>session</type>
  <listen>unix:tmpdir=/tmp</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*"/>
    <allow receive_sender="*"/>
    <allow own="*"/>
  </policy>
</busconfig>
"""
DESKTOP_BUS_ARG = "--config-file=/etc/nexus-session.conf"


def desktop_guest_config(sandbox, directory):
    """Provide a disposable machine identity and non-activating private bus."""
    config = sandbox.write_guest_config(directory)
    with (config / "machine-id").open("x") as stream:
        stream.write(uuid.uuid4().hex + "\n")
    (config / "machine-id").chmod(0o600)
    with (config / "nexus-session.conf").open("x") as stream:
        stream.write(DESKTOP_BUS_CONFIG)
    (config / "nexus-session.conf").chmod(0o600)
    return config


def desktop_unit_properties(service_log):
    # RLIMIT_FSIZE is inherited by WebKit subprocesses, not only log writes.
    # Match the previously successful isolated CI supervisor's 1 GiB limit.
    return [
        "--property=Type=exec", "--property=KillMode=control-group",
        "--property=StandardOutput=append:" + str(service_log),
        "--property=StandardError=append:" + str(service_log),
        "--property=LimitFSIZE=1G",
        "--property=RuntimeMaxSec=180", "--property=TimeoutStopSec=5s",
        "--property=MemoryMax=4G", "--property=CPUQuota=200%",
        "--property=TasksMax=128", "--property=NoNewPrivileges=yes",
        "--property=LimitCORE=0", "--property=UMask=0077",
    ]


def desktop_probe_argv(sha):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Exact fixture release required")
    # Match the already validated Xvfb smoke contract: Xvfb opens a real
    # guest file, not the inherited systemd journal socket.
    return ["/bin/sh", "-c", load("validation-plan").XVFB_WRAPPER,
            "nexus-managed-desktop", "/usr/bin/dbus-run-session", DESKTOP_BUS_ARG, "--",
            "/usr/bin/python3", "-u", "-I", "-B",
            "/desktop-probe.py", sha]


def report_options(report):
    raw = _read_private(report, 128 * 1024)
    doc = json.loads(raw)
    artifact = doc["artifact"]
    name = artifact["name"]
    if not re.fullmatch(doc["head_sha"] + r"-[0-9a-f]{32}", name):
        raise ValueError("Invalid artifact name")
    source = report.parent / "artifacts" / name
    return source, dict(base=doc["base_sha"], head=doc["head_sha"],
        artifact_sha256=artifact["sha256"], report_sha256=hashlib.sha256(raw).hexdigest(),
        executor_sha256=doc["executor_sha256"],
        seed_sha256=doc["preflight"]["dependency_seed"]["sha256"])


@contextmanager
def fixture_services(root, security, scratch, *, driver=None):
    """Only the systemd/transport boundary is replaced for test isolation."""
    launcher = load("launch-managed")
    sandbox = load("sandbox-check")
    home = scratch / "home"
    home.mkdir(mode=0o700)
    config = sandbox.write_guest_config(scratch / "etc")
    sockets = scratch / "socket"
    sockets.mkdir(mode=0o700)
    endpoint = sockets / "api.sock"
    if len(os.fsencode(endpoint)) >= 100:
        raise ValueError("Test socket path too long")
    name = "nexus-lifecycle-test-" + uuid.uuid4().hex
    backend, desktop = name + "-backend.service", name + "-desktop.service"
    saved = (services.BACKEND, services.DESKTOP, services.systemctl,
             services.require_inactive, services.http.client.HTTPConnection)
    connection = saved[-1]
    desktop_receipt = None

    class UnixHTTP(connection):
        def connect(self):
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.settimeout(self.timeout)
            try:
                self.sock.connect(str(endpoint))
            except BaseException:
                self.sock.close()
                raise

    def inactive(unit):
        if unit not in (backend, desktop):
            raise AssertionError("Not a fixture unit")
        result = subprocess.run(["/usr/bin/systemctl", "--user", "show", unit,
            "--property=ActiveState,LoadState,ControlGroup"], capture_output=True,
            text=True, timeout=15)
        fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        if fields.get("LoadState") == "not-found" and fields.get("ActiveState") == "inactive":
            return
        if result.returncode or fields.get("ActiveState") != "inactive" or fields.get("ControlGroup"):
            raise RuntimeError("Fixture service not inactive")

    def control(action, *units):
        nonlocal desktop_receipt
        if not units or any(unit not in (backend, desktop) for unit in units):
            raise AssertionError("Not a fixture unit")
        if action == "is-active":
            return subprocess.run(["/usr/bin/systemctl", "--user", action, *units],
                                  capture_output=True, text=True, timeout=15)
        if action == "stop":
            for unit in units:
                result = subprocess.run(["/usr/bin/systemctl", "--user", "stop", unit],
                                        capture_output=True, text=True, timeout=20)
                inactive(unit)
            if backend in units:
                endpoint.unlink(missing_ok=True)
            if desktop in units:
                desktop_receipt = None
            return
        if action == "start" and units == (desktop,) and driver is not None:
            return start_desktop()
        if action != "start" or units != (backend,):
            raise AssertionError("Unexpected fixture service operation")
        inactive(backend)
        # Wait for --collect to unload the previous transient unit before
        # reusing its unique test name during activation or rollback.
        deadline = time.monotonic() + 8
        while True:
            status = subprocess.run(["/usr/bin/systemctl", "--user", "show", backend,
                "--property=LoadState", "--value"], capture_output=True, text=True, timeout=5)
            if status.stdout.strip() == "not-found":
                break
            if time.monotonic() >= deadline:
                raise RuntimeError("Previous fixture unit did not unload")
            time.sleep(0.2)
        endpoint.unlink(missing_ok=True)
        cwd, argv, env = launcher.launch_plan(root, security, "backend")
        sha = env["NEXUS_MANAGED_RELEASE"]
        release = root / "releases" / sha
        state = root / "state" / sha
        if Path(argv[0]) != release / "runtime/python/bin/python3.12":
            raise ValueError("Unexpected launcher interpreter")
        command = sandbox.sandbox_prefix(shutil.which("bwrap"), run_home=home, config_dir=config) + [
            "--dir", "/fixture",
            "--ro-bind", str(root), "/fixture/managed",
            "--ro-bind", str(release), "/release",
            "--bind", str(state), "/fixture/managed/state/" + sha,
            "--bind", str(security), "/fixture/security",
            "--bind", str(sockets), "/socket",
            "--setenv", "XDG_DATA_HOME", "/fixture/managed/state/" + sha,
            "--setenv", "NEXUS_GUARDIAN_ROOT", "/fixture/security",
            "--setenv", "NEXUS_SESSION_MODE", "offline",
            "--setenv", "NEXUS_GITHUB_AUTH", "0",
            "--setenv", "OLLAMA_NO_CLOUD", "1",
            "--setenv", "NEXUS_MANAGED_RELEASE", sha,
            "--chdir", "/release/apps/backend", "--",
            "/release/runtime/python/bin/python3.12", "-I", "-B", "-m", "uvicorn",
            "nexus.main:app", "--app-dir", "/release/apps/backend", "--uds", "/socket/api.sock",
        ]
        return subprocess.run(["/usr/bin/systemd-run", "--user", "--collect",
            "--unit=" + backend, "--property=Type=exec", "--property=KillMode=control-group",
            "--property=RuntimeMaxSec=180", "--property=TimeoutStopSec=5s",
            "--property=MemoryMax=4G", "--property=CPUQuota=200%",
            "--property=TasksMax=128", "--property=NoNewPrivileges=yes",
            "--property=LimitCORE=0", "--property=UMask=0077", "--", *command],
            check=True, timeout=30, stdin=subprocess.DEVNULL)

    def start_desktop():
        nonlocal desktop_receipt
        inactive(desktop)
        deadline = time.monotonic() + 8
        while True:
            result = subprocess.run(["/usr/bin/systemctl", "--user", "show", desktop,
                "--property=LoadState", "--value"], capture_output=True, text=True, timeout=5)
            if result.stdout.strip() == "not-found":
                break
            if time.monotonic() >= deadline:
                raise RuntimeError("Previous fixture desktop did not unload")
            time.sleep(0.2)
        cwd, argv, env = launcher.launch_plan(root, security, "desktop")
        sha = env["NEXUS_MANAGED_RELEASE"]
        release = root / "releases" / sha
        state = state_root(root, sha)
        if Path(argv[0]) != release / "apps/desktop/src-tauri/target/release/nexus-desktop":
            raise ValueError("Unexpected packaged desktop executable")
        if not services.healthy(state / "nexus/foundation", sha):
            raise RuntimeError("Fixture backend not healthy before desktop start")
        work = Path(tempfile.mkdtemp(prefix="desktop-", dir=scratch))
        for name in ("home", "data", "receipt"):
            (work / name).mkdir(mode=0o700)
        (work / "home/.local/bin").mkdir(mode=0o700, parents=True)
        (work / "data/nexus/foundation").mkdir(mode=0o700, parents=True)
        desktop_receipt = work / "receipt/ready.json"
        service_log = work / "desktop-service.log"
        service_log.touch(mode=0o600, exist_ok=False)
        desktop_config = desktop_guest_config(sandbox, work / "etc")
        command = sandbox.sandbox_prefix(shutil.which("bwrap"), run_home=work / "home", config_dir=desktop_config) + [
            "--ro-bind", str(release), "/release",
            "--dir", "/var/lib/dbus",
            "--symlink", "/etc/machine-id", "/var/lib/dbus/machine-id",
            "--ro-bind", str(sockets), "/socket",
            "--bind", str(work / "data"), "/desktop-data",
            "--ro-bind", str(state / "nexus/foundation"), "/desktop-data/nexus/foundation",
            "--bind", str(work / "receipt"), "/receipt",
            "--ro-bind", str(driver), "/home/.local/bin/tauri-driver",
            "--ro-bind", str(HERE / "managed-desktop-probe.py"), "/desktop-probe.py",
            "--perms", "0700", "--dir", "/tmp/runtime",
            "--setenv", "XDG_RUNTIME_DIR", "/tmp/runtime",
            "--setenv", "XDG_DATA_HOME", "/desktop-data",
            "--setenv", "XDG_CACHE_HOME", "/home/.cache",
            "--setenv", "XDG_CONFIG_HOME", "/home/.config",
            "--setenv", "GDK_BACKEND", "x11",
            "--setenv", "NO_AT_BRIDGE", "1",
            "--setenv", "GIO_USE_VFS", "local",
            "--setenv", "GTK_USE_PORTAL", "0",
            "--setenv", "NEXUS_WEBKIT_SOFTWARE", "1",
            "--setenv", "WEBKIT_DISABLE_DMABUF_RENDERER", "1",
            "--setenv", "NEXUS_SESSION_MODE", "offline",
            "--chdir", "/release/apps/desktop", "--",
            *desktop_probe_argv(sha),
        ]
        resource_sample = {}
        try:
            result = subprocess.run(["/usr/bin/systemd-run", "--user", "--collect",
                "--unit=" + desktop, *desktop_unit_properties(service_log),
                "--", *command],
                check=True, timeout=30, stdin=subprocess.DEVNULL)
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                sample = fixture_resource_sample(desktop)
                if sample:
                    resource_sample.update(sample)
                if control("is-active", desktop).returncode != 0:
                    raise RuntimeError("Fixture desktop exited")
                if desktop_receipt.exists():
                    receipt = json.loads(_read_private(desktop_receipt, 4096))
                    health = receipt.get("ipc_health", {})
                    if (receipt.get("release_sha") != sha or receipt.get("home_visible") is not True
                            or health.get("release_sha") != sha or health.get("status") != "ok"
                            or health.get("database") != "ok"):
                        raise RuntimeError("Invalid desktop IPC evidence")
                    print("LIVE DESKTOP CGROUP AT IPC:", json.dumps(resource_sample, sort_keys=True), flush=True)
                    print("MANAGED DESKTOP IPC: PASS", sha, flush=True)
                    return result
                time.sleep(0.25)
            raise TimeoutError("Fixture desktop IPC deadline exceeded")
        except BaseException:
            print("LAST LIVE DESKTOP CGROUP:", json.dumps(resource_sample, sort_keys=True), flush=True)
            # Read only the bounded tail of this private synthetic fixture log.
            with service_log.open("rb") as stream:
                stream.seek(max(0, os.fstat(stream.fileno()).st_size - 16384))
                print("=== Desktop fixture diagnostics ===", flush=True)
                print(stream.read(16384).decode("utf-8", errors="replace"), flush=True)
            subprocess.run(["/usr/bin/systemctl", "--user", "show", desktop,
                            "--property=Result,ExecMainStatus,TasksCurrent,TasksMax,MemoryCurrent,MemoryPeak"],
                           check=False, timeout=10, stdin=subprocess.DEVNULL)
            subprocess.run(["/usr/bin/journalctl", "--user-unit", desktop,
                            "--no-pager", "-o", "cat", "-n", "60"],
                           check=False, timeout=15, stdin=subprocess.DEVNULL)
            raise

    services.BACKEND, services.DESKTOP = backend, desktop
    services.systemctl, services.require_inactive = control, inactive
    services.http.client.HTTPConnection = UnixHTTP
    try:
        yield
    finally:
        try:
            control("stop", desktop, backend)
            print("Fixture service stopped:", backend, flush=True)
        finally:
            (services.BACKEND, services.DESKTOP, services.systemctl,
             services.require_inactive, services.http.client.HTTPConnection) = saved


def reviewed_options(report):
    _, options = report_options(report)
    identity = Candidate(options.pop("base"), options.pop("head"))
    return identity, dict(options, reviewed=True)


def clean_bootstrap(report, *, driver=None):
    """Fresh synthetic profile with real report, staging, Guardian and startup."""
    controller = load("managed-install")
    candidate, review = reviewed_options(report)
    artifact, stage_options = report_options(report)
    with tempfile.TemporaryDirectory(prefix=".nxl-", dir=Path.home()) as temporary:
        fixture = Path(temporary)
        root, security, source, scratch = (fixture / x for x in ("managed", "security", "source", "scratch"))
        for path in (root, security, source, scratch):
            path.mkdir(mode=0o700)
        foundation = source / "nexus/foundation"
        foundation.mkdir(mode=0o700, parents=True)
        initialize_schema(source / DATABASE)
        stage_release(root, artifact, report, confirmed=True, **stage_options)
        owner = provision_guardian(security, source / DATABASE, Policy(
            allowed=frozenset({"guardian.stop", "guardian.resume"})), confirmed_quiesced=True)
        assert owner.status()["stopped"]
        guardian = controller.controller_guardian(security)
        journal = UpdateJournal(fixture / "events.db")
        with fixture_services(root, security, scratch, driver=driver):
            try:
                controller.bootstrap_reviewed(root, security, guardian, journal, candidate, report,
                                              source_state=source, **review)
            except PermissionError:
                assert guardian.status()["stopped"]
                assert not os.path.lexists(root / "current")
                assert not (root / "state").exists()
            else:
                raise AssertionError("Stopped Guardian authorized initial selection")
            owner.set_stopped(False)
            result = controller.bootstrap_reviewed(root, security, guardian, journal, candidate, report,
                                                   source_state=source, **review)
            assert selected(root) == candidate.head_sha
            state = result["state"]
            assert not (state / "nexus/foundation/api-token").exists()
            for unit in (services.BACKEND, services.DESKTOP):
                services.require_inactive(unit)
            assert MemoryStore(state / DATABASE).export() == []
            # Explicit operator startup, not a side effect of bootstrap.
            services.start(root, security, desktop=driver is not None)
            assert services.healthy(state / "nexus/foundation", candidate.head_sha)
            assert (state / "nexus/foundation/api-token").is_file()
            assert not (source / "nexus/foundation/api-token").exists()
            if driver is not None:
                assert services.systemctl("is-active", services.DESKTOP).returncode == 0
            assert journal.recent()[0]["event"] == "backup_created"
            services.stop()
            for unit in (services.BACKEND, services.DESKTOP):
                services.require_inactive(unit)
            print("NATIVE CLEAN BOOTSTRAP + EXPLICIT START: PASS", flush=True)


def scenario(base_report, head_report, candidate, *, failure=False, driver=None):
    with tempfile.TemporaryDirectory(prefix=".nxl-", dir=Path.home()) as temporary:
        fixture = Path(temporary)
        root, security, source, scratch = (fixture / x for x in ("managed", "security", "source", "scratch"))
        for path in (root, security, source, scratch):
            path.mkdir(mode=0o700)
        for report in (base_report, head_report):
            artifact, options = report_options(report)
            stage_release(root, artifact, report, confirmed=True, **options)
        foundation = source / "nexus/foundation"
        (foundation / "Vault").mkdir(mode=0o700, parents=True)
        initialize_schema(source / DATABASE)
        MemoryStore(source / DATABASE).add(MEMORY)
        (source / NOTE).write_text("synthetic private note")
        (source / NOTE).chmod(0o600)
        controller = load("managed-install")
        owner = provision_guardian(security, source / DATABASE, Policy(
            allowed=frozenset({"guardian.stop", "guardian.resume"})), confirmed_quiesced=True)
        owner.set_stopped(False)
        guardian = controller.controller_guardian(security)
        journal = UpdateJournal(fixture / "events.db")

        class FaultRuntime(runtime_module.ManagedRuntime):
            def prepare(self, value):
                # The real base backend can persist its own reviewed metadata
                # after bootstrap. Inspect it only once both services stopped.
                for unit in (services.BACKEND, services.DESKTOP):
                    services.require_inactive(unit)
                base_state = state_root(root, value.base_sha)
                self.config_paths = reviewed_fixture_paths(base_state)
                before = {name: hashlib.sha256((base_state / name).read_bytes()).hexdigest()
                          for name in self.config_paths}
                super().prepare(value)
                candidate_state = state_root(root, value.head_sha)
                assert all(hashlib.sha256((candidate_state / name).read_bytes()).hexdigest() == digest
                           for name, digest in before.items()), "Reviewed state bytes changed"
                print("NATIVE REVIEWED STATE PRESERVATION: PASS", flush=True)
                if failure:
                    # Historically supported version, incompatible required object.
                    # Canonical backup accepts the historical snapshot; the real
                    # packaged migration must reject it in the isolated probe.
                    with closing(sqlite3.connect(state_root(root, value.head_sha) / DATABASE)) as db, db:
                        db.execute("UPDATE schema_version SET version=11")
                        db.execute("DROP TRIGGER memory_protected_update")

        with fixture_services(root, security, scratch, driver=driver):
            initial, review = reviewed_options(base_report)
            assert initial.head_sha == candidate.base_sha
            controller.bootstrap_reviewed(root, security, guardian, journal, initial, base_report,
                                          source_state=source, config_paths=(NOTE,), **review)
            assert selected(root) == candidate.base_sha
            for unit in (services.BACKEND, services.DESKTOP):
                services.require_inactive(unit)
            print("NATIVE REVIEWED IMPORT: PASS", flush=True)
            runtime = FaultRuntime(root, security, guardian=guardian, config_paths=(NOTE,), desktop=driver is not None)
            # Prove the previous version can really serve authenticated requests.
            runtime.start(candidate.base_sha)
            runtime.publish(candidate.base_sha)
            installer = Installer(root, guardian, runtime, journal)
            update, review = reviewed_options(head_report)
            assert update == candidate
            evidence = controller.evidence_for(root, candidate, head_report, **review)
            try:
                installer.install(candidate, evidence, guardian.approve(ACTION, scope(candidate)))
            except RuntimeError as exc:
                if not failure or "Isolated restored-state health check failed" not in str(exc):
                    raise
            else:
                if failure:
                    raise AssertionError("Invalid candidate was installed")
            expected = candidate.base_sha if failure else candidate.head_sha
            assert selected(root) == expected and not installer.pending.exists()
            active_state = state_root(root, expected)
            assert services.healthy(active_state / "nexus/foundation", expected)
            assert MemoryStore(active_state / DATABASE).search(MEMORY)[0]["content"] == MEMORY
            assert (active_state / NOTE).read_text() == "synthetic private note"
            assert MemoryStore(source / DATABASE).search(MEMORY)[0]["content"] == MEMORY
            assert guardian.status() == {"stopped": False}
            assert journal.recent()[0]["event"] == ("rolled_back" if failure else "deployed")
            if driver is not None:
                assert services.systemctl("is-active", services.DESKTOP).returncode == 0
                print("MANAGED DESKTOP ROLLBACK: PASS" if failure else "MANAGED DESKTOP UPDATE: PASS", flush=True)
            print("NATIVE ROLLBACK: PASS" if failure else "NATIVE INSTALL: PASS", flush=True)
            if failure:
                # Simulate a process interruption after pointer switch, then
                # revoke authority before recovery. Real services must stop.
                with installer._lock():
                    installer._mark(candidate, guardian.stop_generation())
                    switch_release(root, candidate.base_sha, candidate.head_sha)
                owner.set_stopped(True)
                assert installer.recover_interrupted()
                assert selected(root) == candidate.base_sha
                assert not installer.pending.exists() and guardian.status()["stopped"]
                assert services.systemctl("is-active", services.BACKEND).returncode != 0
                if driver is not None:
                    assert services.systemctl("is-active", services.DESKTOP).returncode != 0
                    print("MANAGED DESKTOP INTERRUPTED RECOVERY: PASS", flush=True)
                print("NATIVE INTERRUPTED RECOVERY + GUARDIAN STOP: PASS", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-report", type=Path, required=True)
    parser.add_argument("--head-report", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--confirm-fixture-test", action="store_true")
    parser.add_argument("--controller-commit", help="Exact reviewed test-controller commit, if distinct from packaged head")
    parser.add_argument("--desktop", action="store_true", help="Exercise real packaged desktop IPC in isolated fixture")
    parser.add_argument("--clean-bootstrap-only", action="store_true", help="Run only the fresh-profile bootstrap and explicit startup")
    args = parser.parse_args()
    if os.getuid() == 0 or not args.confirm_fixture_test:
        parser.error("Explicit normal-user fixture test required")
    os.umask(0o077)
    candidate = Candidate(args.base, args.head)
    checkout = HERE.parents[1]
    actual = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    expected_controller = args.controller_commit or candidate.head_sha
    if actual != expected_controller or subprocess.check_output(["git", "-C", str(checkout), "status", "--porcelain", "--untracked-files=no"]):
        raise ValueError("Exact clean controller checkout required")
    _, base = report_options(args.base_report)
    _, head = report_options(args.head_report)
    if base["head"] != candidate.base_sha or head["base"] != candidate.base_sha or head["head"] != candidate.head_sha:
        raise ValueError("Reports must identify the exact update chain")
    print("FIXTURE ONLY: synthetic data; unique systemd units; no production deployment", flush=True)
    if args.desktop:
        # Reuse only the reviewed driver from the same dependency seed as
        # both packages; copy that binary alone into a private test directory.
        if base["seed_sha256"] != head["seed_sha256"]:
            raise ValueError("Desktop fixture requires matching dependency seed")
        seed_home = args.head_report.parent.parent / "offline-bundle/home"
        seed = load("offline-bundle")
        seed.private_directory(seed_home)
        if seed.inventory(seed_home, independent=True)["sha256"] != head["seed_sha256"]:
            raise PermissionError("Dependency seed digest mismatch")
        source = services.private(seed_home / ".local/bin/tauri-driver")
        with tempfile.TemporaryDirectory(prefix=".nxl-driver-", dir=Path.home()) as work:
            driver = Path(work) / "tauri-driver"
            shutil.copyfile(source, driver)
            driver.chmod(0o700)
            with driver.open("rb") as copied, source.open("rb") as original:
                if hashlib.file_digest(copied, "sha256").digest() != hashlib.file_digest(original, "sha256").digest():
                    raise PermissionError("Driver copy mismatch")
            if args.clean_bootstrap_only:
                clean_bootstrap(args.head_report, driver=driver)
                return
            clean_bootstrap(args.base_report, driver=driver)
            scenario(args.base_report, args.head_report, candidate, driver=driver)
            scenario(args.base_report, args.head_report, candidate, failure=True, driver=driver)
        print("MANAGED DESKTOP LIFECYCLE: PASS (isolated fixture; no production deployment)", flush=True)
    else:
        if args.clean_bootstrap_only:
            clean_bootstrap(args.head_report)
            return
        clean_bootstrap(args.base_report)
        scenario(args.base_report, args.head_report, candidate)
        scenario(args.base_report, args.head_report, candidate, failure=True)
        print("NATIVE LIFECYCLE ACCEPTANCE: PASS (isolated backend services; no production deployment)", flush=True)


if __name__ == "__main__":
    main()
