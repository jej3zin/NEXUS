"""Conservative G6 recovery after a supervisor interruption.

Never start, resume or certify a run. No broad kill or production service
operation. If either exact unit remains live or its cleanup is uncertain,
retain the reservation and require investigation.
"""
from contextlib import contextmanager, nullcontext
import os
from pathlib import Path
import re
import subprocess
import time

from nexus.developer_endurance_ledger import read_run, record_terminal
from nexus.developer_endurance_systemd import unit_for
from nexus.inference_reservation import recover_reservation

FIELDS = ("Id", "LoadState", "ActiveState", "SubState", "MainPID",
          "ControlPID", "ControlGroup", "Job")
CGROUP_ROOT = Path("/sys/fs/cgroup")
MAX_GROUPS = 20000


def units(run_id):
    workload = unit_for(run_id)
    return ("nexus-endurance-supervisor-"+run_id+".service", workload)


def parse_quiescent(unit, raw):
    if not isinstance(raw, str) or len(raw) > 8192:
        return False
    fields = {}
    for line in raw.splitlines():
        key, sep, value = line.partition("=")
        if not sep or key not in FIELDS or key in fields:
            return False
        fields[key] = value
    if set(fields) != set(FIELDS) or fields["Id"] != unit:
        return False
    if fields["Job"] not in {"", "0"}:
        return False
    if fields["MainPID"] != "0" or fields["ControlPID"] != "0":
        return False
    if fields["LoadState"] not in {"loaded", "not-found"}:
        return False
    return (fields["ActiveState"] in {"inactive", "failed"}
            and fields["SubState"] in {"dead", "failed"}
            and fields["ControlGroup"] == "")


def _unit_quiescent(unit):
    # Missing transient units can return nonzero from show; only the complete
    # explicit not-found observation is accepted, not a transport failure.
    result = subprocess.run(
        ("/usr/bin/systemctl", "--user", "show", unit,
         "--property="+",".join(FIELDS)),
        capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
    if result.returncode != 0 and "LoadState=not-found" not in result.stdout.splitlines():
        return False
    return parse_quiescent(unit, result.stdout)


def _groups_quiescent(names, *, check=lambda: None):
    # Verify cgroup v2 and inspect the complete user manager subtree without
    # following links. Missing or unreadable hierarchy is not positive proof.
    if not (CGROUP_ROOT/"cgroup.controllers").is_file():
        return False
    uid = os.getuid()
    base = CGROUP_ROOT/"user.slice"/f"user-{uid}.slice"/f"user@{uid}.service"
    if not base.is_dir() or base.resolve(strict=True) != base:
        return False
    pending = [base]
    count = 0
    while pending:
        check()
        directory = pending.pop()
        count += 1
        if count > MAX_GROUPS:
            return False
        if directory.name in names:
            lines = (directory/"cgroup.events").read_text().splitlines()
            if [line for line in lines if line.startswith("populated ")] != ["populated 0"]:
                return False
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    pending.append(Path(entry.path))
                    if len(pending)+count > MAX_GROUPS:
                        return False
    return True


def verify_quiescent(run_id, *, check=lambda: None):
    names = units(run_id)
    # Observe both before and after the cgroup walk. There must be no
    # active supervisor able to dispatch a new workload under this run.
    def observe(name):
        check()
        result = _unit_quiescent(name)
        check()
        return result

    return (all(observe(name) for name in names)
            and _groups_quiescent(names, check=check)
            and all(observe(name) for name in names))


def reconcile_interrupted(managed, run_id, *, check=lambda: None, publication=nullcontext):
    """Clear a durable reservation only after independent cleanup evidence.

    Recovery preserves an existing terminal outcome. Otherwise it records
    interruption, not success. It cannot issue a grant or restart the test.
    """
    managed = Path(managed)

    def reconcile(exact_id):
        check()
        read_run(managed, exact_id)
        if not verify_quiescent(exact_id, check=check):
            return False
        result = verify_quiescent(exact_id, check=check)
        check()
        return result

    def record_interruption():
        row = read_run(managed, run_id)
        if row["terminal"] is None:
            record_terminal(managed, run_id, state="interrupted")

    check()
    recover_reservation(managed, run_id, verify_quiescent=reconcile, check_admission=check,
                        publication=publication, before_release=record_interruption)
    return read_run(managed, run_id)


RECOVERY_BUDGET_SECONDS = 90


def reconcile_pending(root, guardian, *, cancelled):
    """One bounded attempt by an already authorized managed controller.

    No policy changes, approval issuance, background service launch or
    retry loop. A caller must independently hold the existing Developer
    execution permission. The normal backend read policy does not grant it.
    """
    from nexus.developer_access import ACTION, managed_operation
    from nexus.inference_reservation import reservation_status, InferenceBusy

    root = Path(root)
    deadline = time.monotonic() + RECOVERY_BUDGET_SECONDS
    with managed_operation(root, guardian, action=ACTION) as admission:
        epoch = guardian.epoch

        def check():
            if cancelled():
                raise PermissionError("G6 recovery cancelled")
            if time.monotonic() >= deadline:
                raise TimeoutError("G6 recovery budget exhausted")
            admission()

        @contextmanager
        def publication():
            with guardian.authorized_publication(epoch, (ACTION,)):
                check()
                yield

        check()
        managed = root.parents[3]
        observation = reservation_status(managed)
        check()
        if observation["state"] != "recovery_pending":
            return {"state": observation["state"], "run_id": None,
                    "authorization_to_execute": False}
        run_id = observation["run_id"]
        try:
            row = reconcile_interrupted(managed, run_id, check=check, publication=publication)
        except InferenceBusy:
            # Another cooperating operation obtained the lease first.
            return {"state": "lease_busy", "run_id": None,
                    "authorization_to_execute": False}
        check()
        return {"state": "reconciled", "run_id": run_id,
                "terminal_state": row["terminal"]["state"],
                "authorization_to_execute": False}
