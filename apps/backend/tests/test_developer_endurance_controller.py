"""Fixed pilot entry contract; never launch systemd or inference here."""
import pytest
from nexus import developer_endurance_controller as controller
from test_developer_access import profile


def test_pilot_spec_is_fixed_to_selected_release(profile):
    root, managed, _, _ = profile
    run_id = "c"*32
    spec = controller.pilot_spec(root, run_id, "a"*40, "b"*64, "d"*64)
    assert spec.plan.mode == "pilot"
    assert spec.plan.minimum_rounds == 3
    assert spec.plan.timeout_seconds == 900
    assert spec.supervisor == "nexus-endurance-supervisor-"+run_id+".service"
    assert spec.run_directory == str(managed/"endurance/runs"/run_id)


@pytest.mark.parametrize("run_id,release,digest,models", [
    ("../bad", "a"*40, "b"*64, "d"*64),
    ("c"*32, "f"*40, "b"*64, "d"*64),
    ("c"*32, "a"*40, "bad", "d"*64),
    ("c"*32, "a"*40, "b"*64, "bad"),
])
def test_invalid_pilot_spec_rejected(profile, run_id, release, digest, models):
    with pytest.raises((ValueError, PermissionError)):
        controller.pilot_spec(profile[0], run_id, release, digest, models)


def test_noninteractive_confirmation_rejected(monkeypatch):
    monkeypatch.setattr(controller.sys.stdin, "isatty", lambda: False)
    with pytest.raises(PermissionError, match="Interactive"):
        controller.confirm_pilot({})


@pytest.mark.parametrize("answer,expected", [("PILOTO", True), ("YES", False), ("", False)])
def test_exact_pilot_confirmation(monkeypatch, answer, expected):
    monkeypatch.setattr(controller.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(controller.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: answer)
    assert controller.confirm_pilot({"mode": "pilot"}) is expected


@pytest.mark.parametrize("mode,seconds,rounds", [
    ("pilot", 900, 3), ("8h", 36000, 120), ("72h", 324000, 1080)])
def test_fixed_mode_spec(profile, mode, seconds, rounds):
    spec = controller.run_spec(profile[0], "c"*32, "a"*40, "b"*64, "d"*64, mode)
    assert spec.plan.mode == mode
    assert spec.plan.timeout_seconds == seconds
    assert spec.plan.minimum_rounds == rounds
