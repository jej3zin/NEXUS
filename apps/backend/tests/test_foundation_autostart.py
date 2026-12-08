"""Non-destructive installer tests with a disposable HOME and fake user manager."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/install-autostart.sh"


@pytest.fixture
def installation(tmp_path):
    if os.geteuid() == 0:
        pytest.skip("Standalone installer intentionally refuses root")
    root = tmp_path / "checkout % with spaces"
    script = root / "scripts/install-autostart.sh"
    script.parent.mkdir(parents=True)
    shutil.copyfile(SCRIPT, script)
    python = root / "apps/backend/.venv/bin/python"
    python.parent.mkdir(parents=True)
    python.write_text("#!/bin/sh\nexit 0\n")
    python.chmod(0o700)
    home = tmp_path / "home"
    home.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "systemctl.log"
    ctl = bin_dir / "systemctl"
    ctl.write_text("""#!/bin/sh
printf '%s\\n' "$*" >> "$CALL_LOG"
case "$2" in
 list-unit-files|list-units) printf '%s' "$MANAGED_UNITS";;
 show) printf '%s' "$UNIT_FRAGMENT";;
 daemon-reload|enable) ;;
 *) exit 90;;
esac
""")
    ctl.chmod(0o700)
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home/".config"),
               XDG_DATA_HOME=str(home/".local/share"), PATH=str(bin_dir)+os.pathsep+os.environ["PATH"],
               CALL_LOG=str(log), MANAGED_UNITS="", UNIT_FRAGMENT="")
    target = home / ".config/systemd/user/nexus-foundation.service"
    def run(*args):
        return subprocess.run(["bash",str(script),*args],env=env,capture_output=True,text=True,timeout=10)
    return run, env, target, log


def test_help_does_not_touch_manager(installation):
    run, _, target, log = installation
    assert run().returncode == 0
    assert not target.exists() and not log.exists()


def test_standalone_enable_is_idempotent_without_start(installation):
    run, _, target, log = installation
    legacy = target.with_name("nexus-backend.service")
    legacy.parent.mkdir(parents=True)
    legacy.write_text("preserve legacy")
    result = run("--enable-standalone")
    assert result.returncode == 0, result.stderr
    unit = target.read_text()
    assert "nexus.main:app" in unit and "--port 8765" in unit
    assert "checkout %% with spaces" in unit
    assert "NEXUS_SESSION_MODE=offline" in unit
    assert run("--enable-standalone").returncode == 0
    assert target.read_text() == unit
    assert legacy.read_text() == "preserve legacy"
    calls = log.read_text().splitlines()
    assert "--user enable nexus-foundation.service" in calls
    assert not any(x.split()[1] in {"start","restart","stop","disable"} for x in calls)


@pytest.mark.parametrize("mode", ["directory", "unit", "loaded", "different", "symlink", "foreign"])
def test_refuses_conflicts(installation,mode):
    run, env, target, log = installation
    target.parent.mkdir(parents=True)
    if mode == "directory":
        (Path(env["XDG_DATA_HOME"])/"nexus/managed").mkdir(parents=True)
    elif mode == "unit":
        target.with_name("nexus-managed-backend.service").touch()
    elif mode == "loaded":
        env["MANAGED_UNITS"]="nexus-managed-desktop.service enabled\n"
    elif mode == "different":
        target.write_text("existing unit")
    elif mode == "symlink":
        target.symlink_to(target.parent/"missing")
    else:
        env["UNIT_FRAGMENT"]="/usr/lib/systemd/user/nexus-foundation.service"
    result=run("--enable-standalone")
    assert result.returncode != 0
    if mode == "different":
        assert target.read_text()=="existing unit"
    elif mode == "symlink":
        assert target.is_symlink()
    else:
        assert not target.exists()
    if log.exists():
        assert "--user enable" not in log.read_text()
