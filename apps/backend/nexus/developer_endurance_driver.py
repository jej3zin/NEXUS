"""Trusted Linux G6 driver; not a public API or an approval issuer.

Requires an independently launched supervisor unit and an exclusive workload
admission lease supplied by the trusted controller. No caller-controlled argv.
Native admission and isolation must be homologated before wiring to Developer.
"""
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import re
import select
import stat
import subprocess
import time

from nexus.developer_endurance_evidence import read_completion
from nexus.developer_endurance_systemd import FIELDS, ServiceSpec, parse_status
from nexus.guardian_storage import _canonical
from nexus.startup_integrity import verify_release

TOOLS = ("bwrap", "xvfb-run", "Xvfb", "xauth", "ollama", "ip", "nvidia-smi")
SUPERVISOR_FIELDS = "Id,LoadState,ActiveState,SubState,MainPID,ControlGroup"
CGROUP_ROOT = Path("/sys/fs/cgroup")
CUDA_RUNTIME = Path("/opt/cuda/targets/x86_64-linux/lib")
CUDA_GUEST = "/opt/cuda/lib64"
CUDA_LIBRARIES = ("libcudart.so.13", "libcublas.so.13", "libcublasLt.so.13")


def _run(argv, timeout=10):
    return subprocess.run(argv, check=True, capture_output=True, text=True,
                          timeout=timeout, stdin=subprocess.DEVNULL)


def _fields(raw, expected):
    values = {}
    for line in raw.splitlines():
        key, separator, value = line.partition("=")
        if not separator or key in values or key not in expected:
            raise ValueError("Ambiguous systemd observation")
        values[key] = value
    if set(values) != set(expected):
        raise ValueError("Incomplete systemd observation")
    return values


def _supervisor(spec):
    fields = _fields(_run(("/usr/bin/systemctl", "--user", "show", spec.supervisor,
                          "--property="+SUPERVISOR_FIELDS)).stdout,
                     SUPERVISOR_FIELDS.split(","))
    group = fields["ControlGroup"]
    membership = Path("/proc/self/cgroup").read_text().splitlines()
    if (fields["Id"] != spec.supervisor or fields["LoadState"] != "loaded"
            or fields["ActiveState"] != "active" or fields["SubState"] != "running"
            or fields["MainPID"] != str(os.getpid())
            or not group.startswith("/") or Path(group).name != spec.supervisor
            or "0::"+group not in membership):
        raise PermissionError("Independent supervisor identity unavailable")


def _private_file(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _guest_config(directory):
    directory.mkdir(mode=0o700)
    (directory/"fonts").mkdir(mode=0o700)
    uid, gid = os.getuid(), os.getgid()
    for name, data in {
        "passwd": f"nexus:x:{uid}:{gid}:NEXUS:/work/home:/usr/bin/false\n",
        "group": f"nexus:x:{gid}:\n",
        "hosts": "127.0.0.1 localhost\n::1 localhost\n",
        "nsswitch.conf": "passwd: files\ngroup: files\nhosts: files\n",
    }.items():
        _private_file(directory / name, data.encode("ascii"))


def _gpu_nodes():
    nodes = []
    for path in sorted(Path("/dev").glob("nvidia*")):
        if not re.fullmatch(r"nvidia(?:[0-9]+|ctl|-uvm|-uvm-tools|-modeset)", path.name):
            continue
        if not stat.S_ISCHR(path.lstat().st_mode):
            raise PermissionError("Unexpected NVIDIA device")
        nodes.append(str(path))
    if "/dev/nvidiactl" not in nodes or not any(re.fullmatch(r"/dev/nvidia[0-9]+", n) for n in nodes):
        raise RuntimeError("NVIDIA devices unavailable")
    return tuple(nodes)


def _require_cuda_runtime():
    """Fixed Arch CUDA 13 runtime; never bind arbitrary operator paths."""
    if CUDA_RUNTIME.resolve(strict=True) != CUDA_RUNTIME:
        raise PermissionError("Canonical CUDA runtime required")
    for path in (CUDA_RUNTIME, *CUDA_RUNTIME.parents):
        meta = path.lstat()
        if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != 0 or meta.st_mode & 0o022:
            raise PermissionError("Untrusted CUDA runtime directory")
    for name in CUDA_LIBRARIES:
        resolved = (CUDA_RUNTIME / name).resolve(strict=True)
        if resolved.parent != CUDA_RUNTIME:
            raise PermissionError("CUDA runtime library escapes fixed directory")
        meta = resolved.lstat()
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != 0 or meta.st_mode & 0o022:
            raise PermissionError("Untrusted CUDA runtime library")


def workload_command(spec, release, models, work, config, nodes):
    """Fixed argv; inputs are private, verified canonical paths in the caller."""
    argv = ["/usr/bin/bwrap", "--unshare-all", "--die-with-parent",
            "--new-session", "--clearenv", "--ro-bind", "/usr", "/usr",
            "--ro-bind", str(CUDA_RUNTIME), CUDA_GUEST,
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
            "--ro-bind", "/sys", "/sys", "--tmpfs", "/tmp",
            "--perms", "1777", "--dir", "/tmp/.X11-unix",
            "--dir", "/var/lib/xkb", "--dir", "/run", "--dir", "/home",
            "--ro-bind", str(config), "/etc",
            "--ro-bind", str(release), "/release",
            "--ro-bind", str(models), "/models", "--bind", str(work), "/work"]
    for node in nodes:
        if not re.fullmatch(r"/dev/nvidia(?:[0-9]+|ctl|-uvm|-uvm-tools|-modeset)", node):
            raise ValueError("Unexpected GPU device")
        argv.extend(("--dev-bind", node, node))
    if Path("/etc/fonts").is_dir():
        argv.extend(("--ro-bind", "/etc/fonts", "/etc/fonts"))
    for key, value in {
        "PATH": "/usr/bin", "HOME": "/work/home", "TMPDIR": "/work/tmp",
        "LANG": "C.UTF-8", "GDK_BACKEND": "x11",
        "__EGL_VENDOR_LIBRARY_FILENAMES": "/usr/share/glvnd/egl_vendor.d/50_mesa.json",
        "__GLX_VENDOR_LIBRARY_NAME": "mesa", "LIBGL_ALWAYS_SOFTWARE": "1",
        "GALLIUM_DRIVER": "llvmpipe", "LP_NUM_THREADS": "2",
    }.items():
        argv.extend(("--setenv", key, value))
    argv.extend(("--chdir", "/work", "--", "/usr/bin/xvfb-run", "-a",
                 "-e", "/dev/stderr", "/release/runtime/python/bin/python3.12",
                 "-I", "-B", "/release/scripts/consolidation/endurance_pilot.py",
                 "--expected-commit", spec.plan.release_sha, "--release-digest",
                 spec.plan.release_digest, "--model-store", "/models", "--managed-cuda", "--confirm",
                 *spec.plan.pilot_arguments()))
    return tuple(argv)


class SystemdDriver:
    def __init__(self, managed, spec, *, check_exclusive):
        if type(spec) is not ServiceSpec or not callable(check_exclusive):
            raise ValueError("Fixed service and trusted workload lease required")
        self.managed = Path(managed)
        self.spec = spec
        self.check_exclusive = check_exclusive
        self.release = self.managed / "releases" / spec.plan.release_sha
        self.models = self.managed / "endurance/models"
        self.directory = self.managed / "endurance/runs" / spec.run_id
        if str(self.directory) != spec.run_directory:
            raise ValueError("G6 run directory outside managed storage")
        self.attempted = False
        self.stopped = False
        self.invocation = None
        self.group = None
        self.succeeded = False
        self.verified = False

    def _bind(self, run_id):
        if run_id != self.spec.run_id:
            raise PermissionError("G6 run mismatch")

    def verify(self, plan, run_id, check):
        # A failed revalidation must never leave a previous success usable.
        self.verified = False
        self._bind(run_id)
        if plan != self.spec.plan or os.getuid() == 0:
            raise PermissionError("G6 requires approved normal-user plan")
        self.check_exclusive()
        _supervisor(self.spec)
        for path in (self.managed, self.managed/"releases", self.release,
                     self.managed/"approvals", self.managed/"endurance",
                     self.models, self.directory.parent):
            _canonical(path, True)
        approval = self.managed/"approvals"/(plan.release_sha+".sha256")
        _canonical(approval)
        with approval.open("rb") as stream:
            if stream.read(66) != (plan.release_digest+"\n").encode("ascii"):
                raise PermissionError("G6 release approval mismatch")
        marker = self.release/"approved-release"
        _canonical(marker)
        with marker.open("rb") as stream:
            if stream.read(42) != (plan.release_sha+"\n").encode("ascii"):
                raise PermissionError("G6 release identity mismatch")
        last = 0.0

        def bounded_check():
            nonlocal last
            now = time.monotonic()
            if now-last >= 1:
                check()
                self.check_exclusive()
                last = now

        verify_release(self.release, plan.release_digest, bounded_check)
        verify_release(self.models, plan.model_store_digest, bounded_check)
        check()
        self.check_exclusive()
        self.verified = True
        return True

    def start(self, plan, run_id, check):
        self._bind(run_id)
        if plan != self.spec.plan or not self.verified or self.attempted or self.stopped:
            raise PermissionError("G6 start not permitted")
        _supervisor(self.spec)
        self.check_exclusive()
        for tool in TOOLS:
            path = Path("/usr/bin")/tool
            if not os.access(path, os.X_OK) or path.stat().st_uid != 0:
                raise RuntimeError("Required host tool unavailable: "+tool)
        _require_cuda_runtime()
        self.directory.mkdir(mode=0o700)
        work, config = self.directory/"work", self.directory/"etc"
        work.mkdir(mode=0o700)
        for name in ("home", "tmp"):
            (work/name).mkdir(mode=0o700)
        _guest_config(config)
        for name in ("runner.jsonl", "runner.stderr"):
            _private_file(self.directory/name, b"")
        # Never take over an existing service, even with a matching name.
        existing = subprocess.run(self.spec.show_command(), capture_output=True,
                                  text=True, timeout=10, stdin=subprocess.DEVNULL)
        fields = _fields(existing.stdout, FIELDS)
        if fields["Id"] != self.spec.unit or fields["LoadState"] != "not-found":
            raise PermissionError("G6 service already exists or cannot be identified")
        argv = workload_command(self.spec, self.release, self.models, work, config, _gpu_nodes())
        check()
        self.check_exclusive()
        self.attempted = True
        _run(("/usr/bin/systemd-run", "--user", "--unit="+self.spec.unit,
              *("--property="+p for p in self.spec.properties()), "--", *argv), timeout=20)
        self.poll(run_id)

    def poll(self, run_id):
        self._bind(run_id)
        self.check_exclusive()
        _supervisor(self.spec)
        state = parse_status(self.spec, _run(self.spec.show_command()).stdout,
                             expected_invocation=self.invocation, expected_cgroup=self.group)
        if self.group is not None and self.group != state["cgroup"]:
            raise PermissionError("G6 cgroup replaced")
        self.invocation, self.group = state["invocation"], state["cgroup"]
        self.succeeded = state["state"] == "succeeded"
        return state["state"]

    def stop(self, run_id):
        self._bind(run_id)
        if self.attempted:
            _run(self.spec.stop_command(), timeout=20)
        self.stopped = True

    def quiescent(self, run_id):
        self._bind(run_id)
        if not self.stopped:
            return False
        if not self.attempted:
            return True
        # Unknown start identity never yields a verified success.
        if self.group is None:
            return False
        path = CGROUP_ROOT/self.group.lstrip("/")
        # Confirm cgroup v2 is available; absence of the group is meaningful
        # only after systemctl stop succeeded against the known run.
        if not (CGROUP_ROOT/"cgroup.controllers").is_file():
            return False
        try:
            events = (path/"cgroup.events").read_text().splitlines()
        except FileNotFoundError:
            return not path.exists()
        return [line for line in events if line.startswith("populated ")] == ["populated 0"]

    def completion(self, run_id):
        self._bind(run_id)
        if not self.succeeded or not self.quiescent(run_id):
            raise PermissionError("G6 completion unavailable")
        return read_completion(self.spec.plan, self.directory/"runner.jsonl",
                               exit_code=0, check=self.check_exclusive)


@contextmanager
def hold_sleep(run_id):
    """A fixed, process-lifetime logind inhibitor; no persistent power changes.

    The supervisor owns the input pipe. EOF on normal exit or supervisor
    death releases cat and hence the inhibitor. The enclosing transient
    service's cgroup and runtime budget also bound the child lifetime.
    """
    if type(run_id) is not str or re.fullmatch(r"[0-9a-f]{32}", run_id) is None:
        raise ValueError("Invalid G6 inhibitor identity")
    marker = b"NEXUS-G6-READY\n"
    command = ("/usr/bin/systemd-inhibit", "--what=sleep:handle-lid-switch",
               "--mode=block", "--who=NEXUS-G6-"+run_id,
               "--why=Authorized isolated G6 endurance; temporary",
               "/usr/bin/cat")
    process = subprocess.Popen(command, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, bufsize=0,
                               close_fds=True)
    def check():
        if process.poll() is not None:
            raise PermissionError("G6 sleep inhibitor lost")
    try:
        # systemd-inhibit starts cat only after obtaining the lock. A bounded
        # pipe round trip distinguishes successful acquisition from mere spawn.
        process.stdin.write(marker)
        observed = bytearray()
        deadline = time.monotonic() + 10
        while len(observed) < len(marker):
            remaining = deadline-time.monotonic()
            if remaining <= 0 or not select.select([process.stdout], [], [], remaining)[0]:
                raise PermissionError("G6 sleep inhibitor acquisition timed out")
            part = os.read(process.stdout.fileno(), len(marker)-len(observed))
            if not part:
                raise PermissionError("G6 sleep inhibitor unavailable")
            observed.extend(part)
        if observed != marker:
            raise PermissionError("G6 sleep inhibitor handshake invalid")
        check()
        yield check
    finally:
        try:
            process.stdin.close()
        finally:
            try:
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=3)
            finally:
                process.stdout.close()


def run_reserved(root, guardian, spec, approval, *, cancelled):
    """Trusted supervisor entry primitive, not yet exposed to Developer.

    Only enable after all production inference paths honor normal_inference
    and the independent supervisor startup/recovery flow is homologated.
    Failure retains the durable marker for exact-run recovery.
    """
    from nexus.developer_access import ACTION as DEVELOPER_ACTION
    from nexus.developer_endurance_supervisor import authorized_run, _supervise_admitted
    from nexus.developer_endurance_ledger import record_intent, record_completion, require_pretest, require_prior_pilot
    from nexus.inference_reservation import endurance_lifecycle, endurance_reservation
    from nexus.managed_guardian import managed_identity

    if type(spec) is not ServiceSpec:
        raise ValueError("Expected fixed G6 service")
    root = Path(root)
    identity = managed_identity(root)
    if (identity is None or guardian.path != identity.security_root/"guardian.db"
            or identity.release_sha != spec.plan.release_sha):
        raise PermissionError("Managed Guardian and selected G6 release required")
    managed = root.parents[3]
    # The workload must bind to this process's dedicated supervisor unit.
    _supervisor(spec)
    # Consume the exact one-use approval before writing intent or reserving
    # inference. Keep admission alive through result publication.
    with endurance_lifecycle(managed) as lifecycle, authorized_run(root, guardian, spec.plan, approval) as admission:
        epoch = guardian.epoch
        awake = lambda: None

        def check_admission():
            if cancelled():
                raise PermissionError("G6 cancelled")
            lifecycle()
            admission()
            awake()

        check_admission()
        require_prior_pilot(managed, spec.plan, check=check_admission)
        require_pretest(managed, spec.plan, check=check_admission)
        check_admission()
        with ExitStack() as resources:
            # The callback runs under the exclusive inference lease, after
            # rejecting an existing recovery marker. No host power action
            # or intent is permitted for a busy reservation. Keep the
            # inhibitor alive through cleanup and durable publication.
            def publish_intent():
                nonlocal awake
                check_admission()
                awake = resources.enter_context(hold_sleep(spec.run_id))
                check_admission()
                record_intent(managed, spec.run_id, spec.plan)
                check_admission()

            with endurance_reservation(managed, spec.run_id, before_marker=publish_intent) as (check, finish):
                driver = SystemdDriver(managed, spec, check_exclusive=check)
                result = _supervise_admitted(spec.plan, driver, spec.run_id,
                                             check_admission, cancelled=cancelled)
                if not driver.quiescent(spec.run_id):
                    raise PermissionError("G6 cleanup unverified")
                # Only the short durable publication holds Guardian control.
                # The one-use G6 approval and original admission remain required.
                with guardian.authorized_publication(epoch, (DEVELOPER_ACTION,)):
                    check_admission()
                    check()
                    if not driver.quiescent(spec.run_id):
                        raise PermissionError("G6 cleanup unverified at publication")
                    record_completion(managed, spec.run_id, result)
                    check_admission()
                    finish(cleanup_verified=driver.quiescent(spec.run_id))
                return result


def confirm_reserved(root, guardian, spec, *, confirm, cancelled):
    """Same-process authorization boundary for a trusted supervisor.

    The future trusted launcher must supply an authenticated human
    confirmation callback, never model output or an HTTP request flag.
    The approval is issued and consumed in this process; no token transfer
    or persisted grant. This helper is not a launcher or public endpoint.
    """
    from nexus.developer_access import managed_operation
    from nexus.developer_endurance import ACTION
    from nexus.developer_endurance_confirmation import review_document
    from nexus.developer_endurance_ledger import require_prior_pilot, require_pretest
    from nexus.developer_endurance_supervisor import CONSUMER
    from nexus.guardian import Decision
    from nexus.inference_reservation import endurance_lifecycle
    from nexus.managed_guardian import managed_identity

    if type(spec) is not ServiceSpec or not callable(confirm) or not callable(cancelled):
        raise ValueError("Fixed G6 specification and trusted callbacks required")
    root = Path(root)
    identity = managed_identity(root)
    if (identity is None or not guardian.shared_control
            or guardian.path != identity.security_root/"guardian.db"
            or identity.release_sha != spec.plan.release_sha):
        raise PermissionError("Managed Guardian and selected G6 release required")
    _supervisor(spec)
    with endurance_lifecycle(root.parents[3]) as lifecycle, managed_operation(
            root, guardian, approval_action=ACTION) as admission:
        def check():
            lifecycle()
            admission()
            if cancelled():
                raise PermissionError("G6 cancelled")
            if guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED:
                raise PermissionError("G6 requires explicit approval")

        check()
        plan = spec.plan
        require_prior_pilot(root.parents[3], plan, check=check)
        require_pretest(root.parents[3], plan, check=check)
        review = review_document(plan, spec.run_id)
        if confirm(review) is not True:
            raise PermissionError("G6 confirmation declined")
        check()
        _supervisor(spec)
        with guardian.lock:
            check()
            approval = guardian.approve(ACTION, plan.scope(), consumer=CONSUMER)
            check()
        return run_reserved(root, guardian, spec, approval, cancelled=cancelled)
