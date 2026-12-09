"""Dedicated G6 supervision protocol for a trusted managed controller.

The driver is a trusted implementation detail, not an API argument, plugin,
model tool or arbitrary command runner. Its concrete systemd implementation
must bound each call, own the isolated run, retain evidence after stop, and
verify cgroup cleanup. This module alone cannot launch an endurance test.
"""
from contextlib import contextmanager
import re
import time
from uuid import uuid4

from nexus.developer_access import managed_operation
from nexus.developer_endurance import ACTION, EndurancePlan, validate_completion
from nexus.guardian import Decision

CONSUMER = "developer.endurance"
POLL_SECONDS = 2
MAX_POLL_GAP = 30
MAX_SUSPEND_GAP = 2


@contextmanager
def authorized_run(root, guardian, plan, approval):
    if type(plan) is not EndurancePlan:
        raise ValueError("Expected fixed G6 plan")
    if not guardian.shared_control or not approval:
        raise PermissionError("Independent Guardian and scoped approval required")
    with managed_operation(root, guardian, approval_action=ACTION) as admission:
        admission()
        with guardian.lock:
            generation, epoch = guardian.stop_generation(), guardian.epoch
            if guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED:
                raise PermissionError("G6 requires explicit approval")
            guardian.require(ACTION, scope=plan.scope(), approval=approval, consumer=CONSUMER)

        def check():
            admission()
            with guardian.lock:
                if (guardian.status()["stopped"] or guardian.stop_generation() != generation
                        or guardian.epoch != epoch
                        or guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED):
                    raise PermissionError("G6 authorization revoked")

        check()
        yield check
        check()


def _clock():
    return time.monotonic(), time.clock_gettime(time.CLOCK_BOOTTIME)


class Continuity:
    def __init__(self):
        self.started, boot = _clock()
        self.previous = (self.started, boot)

    def observe(self):
        current, boot = _clock()
        prior, prior_boot = self.previous
        gap, boot_gap = current - prior, boot - prior_boot
        if (gap < 0 or boot_gap < 0 or gap > MAX_POLL_GAP
                or abs(boot_gap - gap) > MAX_SUSPEND_GAP):
            raise RuntimeError("G6 supervision continuity lost")
        self.previous = (current, boot)
        return current - self.started


def supervise(root, guardian, plan, approval, driver, *, cancelled, run_id=None):
    """Run the trusted driver once with fail-closed admission and cleanup.

    Driver contract: verify(plan, run_id, check), start(plan, run_id, check),
    poll(run_id) -> running/succeeded/failed, stop(run_id),
    quiescent(run_id) -> bool, completion(run_id) -> strict evidence dict.
    Each call must be bounded; start/stop must address only the unique run.
    verify must check the exact approved release and private model inventory.
    The independently started supervisor supplies its preallocated run_id;
    the default is retained for isolated synthetic drivers.
    """
    if run_id is None:
        run_id = uuid4().hex
    if type(run_id) is not str or re.fullmatch(r"[0-9a-f]{32}", run_id) is None:
        raise ValueError("Invalid G6 run identity")
    with authorized_run(root, guardian, plan, approval) as admission:
        return _supervise_admitted(plan, driver, run_id, admission, cancelled=cancelled)


def _supervise_admitted(plan, driver, run_id, admission, *, cancelled):
    """Internal execution loop; caller must hold authorized_run throughout.

    Kept separate so trusted reservation/publication can occur within the
    same one-use admission. Never expose this helper as an entry point.
    """
    def check():
        if cancelled():
            raise PermissionError("G6 cancelled")
        admission()

    check()
    if driver.verify(plan, run_id, check) is not True:
        raise PermissionError("G6 input integrity unavailable")
    check()
    continuity = Continuity()

    def monitor():
        check()
        elapsed = continuity.observe()
        if elapsed >= plan.timeout_seconds:
            raise TimeoutError("G6 deadline exceeded")
        return elapsed

    try:
        monitor()
        driver.start(plan, run_id, monitor)
        monitor()
        while True:
            monitor()
            state = driver.poll(run_id)
            elapsed = monitor()
            if state == "succeeded":
                break
            if state != "running":
                raise RuntimeError("G6 service failed or unknown")
            time.sleep(POLL_SECONDS)
    finally:
        # Also stop a partially launched service if start raises.
        # Do not check admission before cleanup: revocation must not
        # prevent terminating this run. Cleanup failure cannot pass.
        driver.stop(run_id)
        if driver.quiescent(run_id) is not True:
            raise RuntimeError("G6 cleanup unverified")

    monitor()
    evidence = driver.completion(run_id)
    monitor()
    if type(evidence) is not dict or set(evidence) != {
            "observed_scope", "elapsed_seconds", "rounds", "samples",
            "exact_matches", "pass_event", "exit_code"}:
        raise ValueError("Invalid G6 completion observation")
    # The supervisor's elapsed duration is independent of the runner's
    # reported workload duration; both must meet the mode's minimum.
    if elapsed < plan.minimum_seconds:
        raise ValueError("G6 supervisor duration too short")
    if driver.verify(plan, run_id, monitor) is not True:
        raise PermissionError("G6 final input integrity unavailable")
    monitor()
    result = validate_completion(plan, run_id=run_id, continuous=True,
                                 cleanup_verified=True, integrity_verified=True,
                                 **evidence)
    if result["elapsed_seconds"] > elapsed:
        raise ValueError("G6 reported duration exceeds observation")
    check()
    return result
