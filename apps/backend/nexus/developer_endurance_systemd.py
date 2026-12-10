"""Fixed G6 systemd command and observation contracts.

No subprocesses are started by this module. A trusted controller must verify
the pinned inputs and implement isolated mounts, leases and service admission
before dispatching any of these commands.
"""
from dataclasses import dataclass
from pathlib import Path
import re

from nexus.developer_endurance import EndurancePlan

UNIT_RE = re.compile(r"nexus-endurance-[0-9a-f]{32}\.service")
SUPERVISOR_RE = re.compile(r"nexus-endurance-supervisor-[0-9a-f]{32}\.service")
FIELDS = ("Id", "LoadState", "ActiveState", "SubState", "Result",
          "ExecMainCode", "ExecMainStatus", "InvocationID", "ControlGroup")


def unit_for(run_id):
    if type(run_id) is not str or re.fullmatch(r"[0-9a-f]{32}", run_id) is None:
        raise ValueError("Invalid G6 run identity")
    return "nexus-endurance-" + run_id + ".service"


def _path(path):
    # Unit property strings must never contain systemd specifiers, whitespace,
    # shell fragments, or ambiguous path syntax. This is not path verification.
    if (type(path) is not str or re.fullmatch(r"/[A-Za-z0-9_./-]+", path) is None
            or str(Path(path)) != path or ".." in Path(path).parts or path == "/"):
        raise ValueError("Invalid fixed G6 path")
    return path


@dataclass(frozen=True, slots=True)
class ServiceSpec:
    plan: EndurancePlan
    run_id: str
    supervisor: str
    run_directory: str

    def __post_init__(self):
        if type(self.plan) is not EndurancePlan:
            raise ValueError("Expected fixed G6 plan")
        unit_for(self.run_id)
        if type(self.supervisor) is not str or SUPERVISOR_RE.fullmatch(self.supervisor) is None:
            raise ValueError("Dedicated G6 supervisor unit required")
        if self.supervisor != "nexus-endurance-supervisor-" + self.run_id + ".service":
            raise ValueError("G6 supervisor identity mismatch")
        if Path(_path(self.run_directory)).name != self.run_id:
            raise ValueError("G6 run directory identity mismatch")

    @property
    def unit(self):
        return unit_for(self.run_id)

    def properties(self):
        # The actual launch must additionally verify the supervisor is active,
        # bind verified inputs read-only and use an isolated network namespace.
        # BindsTo + After prevents the workload surviving supervisor loss.
        return (
            "Type=exec", "RemainAfterExit=yes", "Restart=no",
            "BindsTo=" + self.supervisor, "After=" + self.supervisor,
            "KillMode=control-group", "TimeoutStopSec=10s",
            "RuntimeMaxSec=" + str(self.plan.timeout_seconds),
            "MemoryMax=8G", "MemorySwapMax=2G", "CPUQuota=200%",
            "TasksMax=256", "LimitCORE=0", "LimitNOFILE=1024",
            "LimitFSIZE=134217728", "UMask=0077", "NoNewPrivileges=yes",
            "StandardOutput=append:" + self.run_directory + "/runner.jsonl",
            "StandardError=append:" + self.run_directory + "/runner.stderr",
        )

    def show_command(self):
        return ("/usr/bin/systemctl", "--user", "show", self.unit,
                "--property=" + ",".join(FIELDS))

    def stop_command(self):
        return ("/usr/bin/systemctl", "--user", "stop", self.unit)


def parse_status(spec, raw, *, expected_invocation=None, expected_cgroup=None):
    if type(spec) is not ServiceSpec or type(raw) is not str or len(raw) > 8192:
        raise ValueError("Invalid G6 service observation")
    fields = {}
    for line in raw.splitlines():
        key, sep, value = line.partition("=")
        if not sep or key not in FIELDS or key in fields:
            raise ValueError("Ambiguous G6 service observation")
        fields[key] = value
    if set(fields) != set(FIELDS) or fields["Id"] != spec.unit:
        raise ValueError("G6 service identity unavailable")
    if fields["LoadState"] != "loaded":
        raise RuntimeError("G6 service not loaded")
    invocation = fields["InvocationID"]
    if re.fullmatch(r"[0-9a-f]{32}", invocation) is None or invocation == "0"*32:
        raise RuntimeError("G6 invocation identity unavailable")
    if expected_invocation is not None and invocation != expected_invocation:
        raise PermissionError("G6 invocation replaced")
    active, sub = fields["ActiveState"], fields["SubState"]
    group = fields["ControlGroup"]
    # systemd can collect an empty cgroup when the main process exits.
    # Recover only a previously observed identity of the same invocation,
    # never synthesize a group or accept a missing identity while running.
    if not group and expected_invocation is not None and expected_cgroup is not None:
        if ((active, sub) == ("active", "exited")
                or active in {"failed", "inactive", "deactivating"}):
            group = expected_cgroup
    if (not group.startswith("/") or Path(group).name != spec.unit
            or str(Path(group)) != group or ".." in Path(group).parts):
        raise RuntimeError("G6 cgroup identity unavailable")
    if expected_cgroup is not None and group != expected_cgroup:
        raise PermissionError("G6 cgroup replaced")
    if active == "active" and sub == "exited":
        state = ("succeeded" if fields["Result"] == "success"
                 and fields["ExecMainCode"] == "1"
                 and fields["ExecMainStatus"] == "0" else "failed")
    elif (active, sub) in {("active", "running"), ("activating", "start"),
                           ("activating", "start-pre"), ("activating", "start-post")}:
        state = "running"
    elif active in {"failed", "inactive", "deactivating"}:
        state = "failed"
    else:
        raise RuntimeError("Unexpected G6 service state")
    return {"state": state, "invocation": invocation, "cgroup": group}
