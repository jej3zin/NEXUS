"""Discovery uses real disposable Git repositories, never a remote server."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess

import pytest
import monitor


@pytest.fixture
def checkout(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    config = tmp_path / "config"
    config.mkdir(mode=0o700)
    state = tmp_path / "state"
    state.mkdir(mode=0o700)

    def git(*args):
        return subprocess.run(["/usr/bin/git", "-C", str(repo),
            "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
            check=True, capture_output=True, text=True).stdout.strip()

    git("init")
    git("commit", "--allow-empty", "-m", "base")
    base = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/master", base)
    return repo, config, state, git, base


def run(checkout, *, network=False, manual=False):
    repo, config, state, _, _ = checkout
    report = state / ("remote-status.json" if network else "status.json")
    code = monitor.run(repo, report, manual=manual, network=network, config=config)
    return code, json.loads(report.read_text())


def test_offline_default(checkout):
    code, report = run(checkout)
    assert code == 0 and report["state"] == "up_to_date"
    assert report["network_requested"] is False
    assert report["base_sha"] == report["head_sha"] == checkout[-1]
    assert not (checkout[2] / "events.db").exists()
    assert (checkout[2] / "status.json").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("mode,manual,network,expected", [
    ("disabled", False, False, "disabled"),
    ("disabled", True, False, "disabled"),
    ("manual", False, False, "manual_required"),
    ("manual", True, False, "up_to_date"),
    ("supervised", False, False, "up_to_date"),
    ("autonomous", False, False, "up_to_date"),
    ("supervised", False, True, "network_denied"),
    ("autonomous", False, True, "network_denied"),
])
def test_modes(checkout, mode, manual, network, expected):
    (checkout[1] / "mode").write_text(mode)
    code, report = run(checkout, manual=manual, network=network)
    assert code == 0 and report["state"] == expected


def test_legacy_network_marker_never_fetches(checkout, monkeypatch):
    (checkout[1] / "allow-network").touch(mode=0o600)
    monkeypatch.setattr(monitor, "git", lambda *a, **k: pytest.fail("remote Git forbidden"))
    code, report = run(checkout, network=True)
    assert code == 0 and report["state"] == "network_denied"
    assert not (checkout[2] / "events.db").exists()


def test_candidate_discovery_deduplicated_without_checkout_mutation(checkout):
    repo, config, state, git, base = checkout
    git("commit", "--allow-empty", "-m", "candidate")
    head = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/master", head)
    git("checkout", "--detach", base)
    (repo / "untracked").write_text("preserve")
    for _ in range(2):
        code, report = run(checkout)
        assert code == 0 and report["state"] == "review_required"
        assert report["base_sha"] == base and report["head_sha"] == head
        assert report["dirty"] is True
    assert git("rev-parse", "HEAD") == base
    assert (repo / "untracked").read_text() == "preserve"
    with sqlite3.connect(state / "events.db") as db:
        assert db.execute("SELECT actor,event,base_sha,head_sha FROM local_update_events").fetchall() == [
            ("nexus", "discovered", base, head)]
    assert (state / "events.db").stat().st_mode & 0o777 == 0o600


def test_divergent_ref_blocks(checkout):
    _, _, state, git, base = checkout
    git("commit", "--allow-empty", "-m", "local")
    code, report = run(checkout)
    assert code == 1 and report["state"] == "blocked"
    assert not (state / "events.db").exists()


def test_filter_configuration_blocks_without_running_filter(checkout):
    repo, _, _, git, _ = checkout
    git("config", "filter.fixture.clean", "touch " + str(repo / "unexpected"))
    code, report = run(checkout)
    assert code == 1 and report["state"] == "blocked"
    assert not (repo / "unexpected").exists()


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "public"])
def test_unsafe_report_is_never_replaced(checkout, tmp_path, kind):
    path = checkout[2] / "status.json"
    outside = tmp_path / "outside"
    outside.write_text("preserve")
    outside.chmod(0o600)
    if kind == "symlink":
        path.symlink_to(outside)
    elif kind == "hardlink":
        os.link(outside, path)
    else:
        path.write_text("preserve")
        path.chmod(0o644)
    with pytest.raises(PermissionError):
        run(checkout)
    assert outside.read_text() == "preserve"
    assert path.read_text() == "preserve"


def test_unsafe_journal_blocks_without_mutation(checkout, tmp_path):
    _, _, state, git, base = checkout
    git("commit", "--allow-empty", "-m", "candidate")
    git("update-ref", "refs/remotes/origin/master", "HEAD")
    git("checkout", "--detach", base)
    outside = tmp_path / "external-journal"
    outside.write_text("preserve")
    outside.chmod(0o600)
    os.link(outside, state / "events.db")
    code, report = run(checkout)
    assert code == 1 and report["state"] == "blocked"
    assert outside.read_text() == "preserve"


def test_invalid_mode_blocks(checkout):
    (checkout[1] / "mode").write_text("invalid")
    code, report = run(checkout)
    assert code == 1 and report["state"] == "blocked"


def test_offline_unit_contract():
    from configparser import ConfigParser
    service = ConfigParser(interpolation=None, strict=True)
    timer = ConfigParser(interpolation=None, strict=True)
    here = Path(monitor.__file__).parent
    service.read(here / "nexus-local-ci.service")
    timer.read(here / "nexus-local-ci.timer")
    assert service["Service"]["RestrictAddressFamilies"] == "AF_UNIX"
    assert service["Service"]["NoNewPrivileges"] == "yes"
    assert service["Service"]["Type"] == "oneshot"
    assert service["Service"]["TimeoutStartSec"] == "180"
    assert "--allow-network" not in service["Service"]["ExecStart"]
    assert "monitor.py" in service["Service"]["ExecStart"]
    assert timer["Timer"]["Unit"] == "nexus-local-ci.service"
    assert timer["Timer"]["OnUnitInactiveSec"] == "5min"


@pytest.mark.parametrize("kind", ["view", "trigger"])
def test_discovery_refuses_incompatible_event_table(checkout, kind):
    _, _, state, git, base = checkout
    git("commit", "--allow-empty", "-m", "candidate")
    git("update-ref", "refs/remotes/origin/master", "HEAD")
    git("checkout", "--detach", base)
    path = state / "events.db"
    with sqlite3.connect(path) as db:
        if kind == "view":
            db.execute("CREATE VIEW local_update_events AS SELECT 1 AS id")
        else:
            db.execute(monitor.EVENT_TABLE)
            db.execute("CREATE TRIGGER unexpected AFTER INSERT ON local_update_events BEGIN DELETE FROM local_update_events; END")
    path.chmod(0o600)
    before = path.read_bytes()
    code, report = run(checkout)
    assert code == 1 and report["state"] == "blocked"
    assert path.read_bytes() == before
