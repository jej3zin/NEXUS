"""Exercise trusted pilot launch planning without starting any services."""
import pytest
from release_integrity import tree_digest
from test_managed_launch_contract import layout, resume, load, SHA

launch = load("launch-endurance")
RUN = "c"*32


@pytest.fixture
def pilot_layout(layout):
    root, security, state, release = layout
    backend = release/"apps/backend/nexus"
    backend.mkdir(mode=0o700)
    (backend/"developer_endurance_controller.py").write_text("# fixture, never executed\n")
    (root/"approvals"/(SHA+".sha256")).write_text(tree_digest(release)+"\n")
    endurance = root/"endurance"
    endurance.mkdir(mode=0o700)
    for name in ("models", "ledger", "runs"):
        (endurance/name).mkdir(mode=0o700)
    (endurance/"models"/"fixture").write_text("fixture")
    return root, security, state, release, tree_digest(endurance/"models")


def test_fixed_pilot_command(pilot_layout):
    root, security, state, release, models = pilot_layout
    resume(security)
    cmd = launch.launch_plan(root, SHA, models, RUN)
    assert cmd[:4] == ["/usr/bin/systemd-run", "--user", "--pty", "--wait"]
    assert "--unit=nexus-endurance-supervisor-"+RUN+".service" in cmd
    assert "--property=RuntimeMaxSec=1200" in cmd
    assert cmd[cmd.index("--")+1:cmd.index("--")+3] == ["/usr/bin/env", "-i"]
    assert "XDG_DATA_HOME="+str(state) in cmd
    assert str(release/"runtime/python/bin/python3.12") in cmd
    assert cmd[-2:] == ["--model-store-digest", models]
    assert "--mode" not in cmd and "--approval" not in cmd


def test_stopped_guardian_denies_pilot(pilot_layout):
    root, _, _, _, models = pilot_layout
    with pytest.raises(PermissionError):
        launch.launch_plan(root, SHA, models, RUN)


@pytest.mark.parametrize("changed", ["release", "models", "selection", "pending"])
def test_pilot_denied_on_changed_inputs(pilot_layout, changed):
    root, security, _, release, models = pilot_layout
    resume(security)
    sha = SHA
    if changed == "release":
        (release/"modified").touch()
    elif changed == "models":
        (root/"endurance/models/fixture").write_text("changed")
    elif changed == "selection":
        sha = "b"*40
    else:
        (root/"pending-install.json").touch()
    with pytest.raises((PermissionError, RuntimeError)):
        launch.launch_plan(root, sha, models, RUN)


@pytest.mark.parametrize("mode,budget", [("pilot", 1200), ("8h", 36300), ("72h", 324300)])
def test_detached_fixed_command(pilot_layout, mode, budget):
    root, security, _, _, models = pilot_layout
    resume(security)
    cmd = launch.launch_plan(root, SHA, models, RUN, mode=mode, approval_peer=123)
    assert cmd[:2] == ["/usr/bin/systemd-run", "--user"]
    assert "--pty" not in cmd and "--wait" not in cmd
    assert "--property=StandardInput=null" in cmd
    assert "--property=StandardOutput=journal" in cmd
    assert "--property=RuntimeMaxSec="+str(budget) in cmd
    assert cmd[-4:] == ["--mode", mode, "--approval-peer", "123"]
    assert "--approval" not in cmd
    if mode != "pilot":
        with pytest.raises(PermissionError):
            launch.launch_plan(root, SHA, models, RUN, mode=mode)


@pytest.mark.parametrize("mode,peer", [("arbitrary", 123), ("pilot", 1), ("8h", True)])
def test_bad_detached_plan(pilot_layout, mode, peer):
    root, security, _, _, models = pilot_layout
    resume(security)
    with pytest.raises(ValueError):
        launch.launch_plan(root, SHA, models, RUN, mode=mode, approval_peer=peer)
