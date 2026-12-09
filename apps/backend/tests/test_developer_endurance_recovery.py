import json

import pytest

from nexus.developer_endurance import EndurancePlan, validate_completion
from nexus.developer_endurance_ledger import record_intent, record_terminal, record_completion, read_run
from nexus.inference_reservation import endurance_reservation, normal_inference, InferenceBusy
from nexus import developer_endurance_recovery as recovery

RUN = "d"*32
PLAN = EndurancePlan("a"*40, "b"*64, "c"*64, "pilot")


@pytest.fixture
def managed(tmp_path):
    root = tmp_path/"managed"
    (root/"endurance/ledger").mkdir(parents=True, mode=0o700)
    for p in (root, root/"endurance"):
        p.chmod(0o700)
    return root


def result():
    return validate_completion(PLAN, run_id=RUN, observed_scope=PLAN.scope(),
                               elapsed_seconds=192.648, rounds=3, samples=43,
                               exact_matches=9, pass_event=PLAN.pass_event,
                               exit_code=0, continuous=True,
                               cleanup_verified=True, integrity_verified=True)


def test_intent_and_terminal_are_immutable(managed):
    record_intent(managed, RUN, PLAN)
    assert read_run(managed, RUN)["terminal"] is None
    with pytest.raises(FileExistsError):
        record_intent(managed, RUN, PLAN)
    with pytest.raises(ValueError):
        record_terminal(managed, RUN, state="completed")
    completed = record_completion(managed, RUN, result())
    assert completed["evidence"]["elapsed_ms"] == 192648
    assert completed["integration_allowed"] is False
    assert read_run(managed, RUN)["terminal"] == completed
    with pytest.raises(FileExistsError):
        record_terminal(managed, RUN, state="interrupted")


def test_invalid_completion_and_tampering(managed):
    record_intent(managed, RUN, PLAN)
    with pytest.raises(ValueError):
        record_completion(managed, RUN, result() | {"rounds": 2})
    record_completion(managed, RUN, result())
    path = managed/"endurance/ledger"/(RUN+".terminal.json")
    row = json.loads(path.read_text())
    row["evidence"]["samples"] += 1
    path.write_text(json.dumps(row))
    with pytest.raises(PermissionError, match="digest"):
        read_run(managed, RUN)


def test_recovery_fails_closed_then_records_interruption(managed, monkeypatch):
    record_intent(managed, RUN, PLAN)
    with endurance_reservation(managed, RUN):
        pass
    monkeypatch.setattr(recovery, "verify_quiescent", lambda _, **kw: False)
    with pytest.raises(PermissionError):
        recovery.reconcile_interrupted(managed, RUN)
    with pytest.raises(InferenceBusy):
        with normal_inference(managed):
            pass
    monkeypatch.setattr(recovery, "verify_quiescent", lambda run, **kw: run == RUN)
    row = recovery.reconcile_interrupted(managed, RUN)
    assert row["terminal"]["state"] == "interrupted"
    assert row["terminal"]["evidence"] is None
    with normal_inference(managed):
        pass


def test_recovery_preserves_completed_record(managed, monkeypatch):
    record_intent(managed, RUN, PLAN)
    with endurance_reservation(managed, RUN):
        completed = record_completion(managed, RUN, result())
    monkeypatch.setattr(recovery, "verify_quiescent", lambda _, **kw: True)
    assert recovery.reconcile_interrupted(managed, RUN)["terminal"] == completed


def status(unit, **changes):
    fields = {"Id": unit, "LoadState": "loaded", "ActiveState": "inactive",
              "SubState": "dead", "MainPID": "0", "ControlPID": "0",
              "ControlGroup": "", "Job": "0"}
    return "\n".join(f"{key}={value}" for key, value in (fields | changes).items())


@pytest.mark.parametrize("change", [
    {"ActiveState": "active"}, {"MainPID": "42"}, {"ControlPID": "42"},
    {"ControlGroup": "/user.slice/test"}, {"Job": "23"},
    {"LoadState": "error"}, {"SubState": "running"}, {"Id": "other.service"},
])
def test_recovery_refuses_ambiguous_service(change):
    unit = recovery.units(RUN)[0]
    assert recovery.parse_quiescent(unit, status(unit))
    assert not recovery.parse_quiescent(unit, status(unit, **change))


def test_cgroup_populated_and_missing_root(tmp_path, monkeypatch):
    monkeypatch.setattr(recovery, "CGROUP_ROOT", tmp_path)
    assert not recovery._groups_quiescent(recovery.units(RUN))
    (tmp_path/"cgroup.controllers").touch()
    import os
    uid = os.getuid()
    parent = tmp_path/"user.slice"/f"user-{uid}.slice"/f"user@{uid}.service"
    group = parent/"app.slice"/recovery.units(RUN)[1]
    group.mkdir(parents=True)
    events = group/"cgroup.events"
    events.write_text("populated 1\n")
    assert not recovery._groups_quiescent(recovery.units(RUN))
    events.write_text("populated 0\n")
    assert recovery._groups_quiescent(recovery.units(RUN))


def test_recovery_observes_both_units_twice(monkeypatch):
    seen = []
    monkeypatch.setattr(recovery, "_unit_quiescent", lambda unit: seen.append(unit) or True)
    monkeypatch.setattr(recovery, "_groups_quiescent", lambda names, **kw: names == recovery.units(RUN))
    assert recovery.verify_quiescent(RUN)
    assert seen == list(recovery.units(RUN))*2


def test_recent_runs_order_and_limit(managed, monkeypatch):
    from nexus import developer_endurance_ledger as ledger
    monkeypatch.setattr(ledger, "RECENT_LIMIT", 2)
    ticks = iter([100, 300, 200])
    monkeypatch.setattr(ledger.time, "time_ns", lambda: next(ticks))
    for run in ("a"*32, "b"*32, "c"*32):
        ledger.record_intent(managed, run, PLAN)
    checks = []
    page = ledger.recent_runs(managed, check=lambda: checks.append(True))
    assert [r["intent"]["run_id"] for r in page["records"]] == ["b"*32, "c"*32]
    assert page["has_more"] is True
    assert all(r["terminal"] is None for r in page["records"])
    assert checks


def test_recent_runs_missing_and_empty_distinct(managed):
    from nexus.developer_endurance_ledger import recent_runs
    assert recent_runs(managed) == {"records": [], "has_more": False}
    (managed/"endurance/ledger").rmdir()
    with pytest.raises(FileNotFoundError):
        recent_runs(managed)


def test_recent_runs_capacity_and_revocation(managed, monkeypatch):
    from nexus import developer_endurance_ledger as ledger
    ledger.record_intent(managed, RUN, PLAN)
    def revoke():
        raise PermissionError("Revoked")
    with pytest.raises(PermissionError):
        ledger.recent_runs(managed, check=revoke)
    monkeypatch.setattr(ledger, "MAX_LEDGER_ENTRIES", 0)
    with pytest.raises(ValueError, match="capacity"):
        ledger.recent_runs(managed)


def test_recent_runs_rejects_malformed_intent(managed):
    from nexus.developer_endurance_ledger import recent_runs
    record_intent(managed, RUN, PLAN)
    path = managed/"endurance/ledger"/(RUN+".intent.json")
    row = json.loads(path.read_text())
    row["scope"] = "wrong"
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="scope"):
        recent_runs(managed)


def test_revoked_during_recovery_retains_marker(managed, monkeypatch):
    from nexus.inference_reservation import MARKER
    record_intent(managed, RUN, PLAN)
    with endurance_reservation(managed, RUN):
        pass
    revoked = False

    def check():
        if revoked:
            raise PermissionError("Revoked during observation")

    def observe(run, **kw):
        nonlocal revoked
        assert run == RUN
        revoked = True
        return True

    monkeypatch.setattr(recovery, "verify_quiescent", observe)
    with pytest.raises(PermissionError, match="Revoked"):
        recovery.reconcile_interrupted(managed, RUN, check=check)
    assert (managed/MARKER).exists()
    assert read_run(managed, RUN)["terminal"] is None


def test_cgroup_scan_checks_cancellation(tmp_path, monkeypatch):
    import os
    monkeypatch.setattr(recovery, "CGROUP_ROOT", tmp_path)
    (tmp_path/"cgroup.controllers").touch()
    uid = os.getuid()
    parent = tmp_path/"user.slice"/f"user-{uid}.slice"/f"user@{uid}.service"
    parent.mkdir(parents=True)
    def cancelled():
        raise PermissionError("Cancelled")
    with pytest.raises(PermissionError, match="Cancelled"):
        recovery._groups_quiescent(recovery.units(RUN), check=cancelled)


def test_publication_denial_preserves_unfinished_run(managed, monkeypatch):
    from contextlib import contextmanager
    from nexus.inference_reservation import MARKER
    record_intent(managed, RUN, PLAN)
    with endurance_reservation(managed, RUN):
        pass
    monkeypatch.setattr(recovery, "verify_quiescent", lambda *a, **kw: True)

    @contextmanager
    def denied():
        raise PermissionError("Publication revoked")
        yield

    with pytest.raises(PermissionError, match="Publication revoked"):
        recovery.reconcile_interrupted(managed, RUN, publication=denied)
    assert (managed/MARKER).exists()
    assert read_run(managed, RUN)["terminal"] is None


def test_recovery_publication_contains_receipt_and_marker_removal(managed, monkeypatch):
    from contextlib import contextmanager
    from nexus.inference_reservation import MARKER
    record_intent(managed, RUN, PLAN)
    with endurance_reservation(managed, RUN):
        pass
    inside = False
    observations = []

    def observe(*args, **kwargs):
        assert not inside
        observations.append(True)
        return True

    @contextmanager
    def publication():
        nonlocal inside
        assert len(observations) == 2
        assert (managed/MARKER).exists()
        assert read_run(managed, RUN)["terminal"] is None
        inside = True
        yield
        assert not (managed/MARKER).exists()
        assert read_run(managed, RUN)["terminal"]["state"] == "interrupted"
        inside = False

    monkeypatch.setattr(recovery, "verify_quiescent", observe)
    recovery.reconcile_interrupted(managed, RUN, publication=publication)
    assert not inside
