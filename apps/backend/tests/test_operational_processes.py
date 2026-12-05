import os
from pathlib import Path

import pytest

from nexus import operational_processes as processes


def node(proc, pid, parent, start, *, children=(), executable=None):
    root = proc / str(pid)
    (root / "task" / str(pid)).mkdir(parents=True)
    (root / "fd").mkdir()
    (root / "fd" / "0").touch()
    fields = ["S"] + ["0"]*21
    fields[1], fields[19], fields[21] = str(parent), str(start), "10"
    (root/"stat").write_text(f"{pid} (synthetic process) "+" ".join(fields))
    (root/"task"/str(pid)/"children").write_text(" ".join(map(str, children)))
    if executable is not None:
        (root/"exe").symlink_to(executable)
    return root


def test_live_backend_observation():
    result = processes.observe(env={})
    assert result["backend"]["processes"] >= 1
    assert result["backend"]["rss_bytes"] > 0
    assert result["desktop_state"] == "not_managed"


def fixture(tmp_path):
    binary = tmp_path/"desktop"
    binary.touch()
    other = tmp_path/"unrelated"
    other.touch()
    node(tmp_path, 10, 1, 100, children=(20, 30, 40))
    node(tmp_path, 20, 10, 200)
    node(tmp_path, 30, 10, 300, children=(31,), executable=binary)
    node(tmp_path, 31, 30, 310)
    node(tmp_path, 40, 10, 400, executable=other)
    return {"NEXUS_PROFILE_LAUNCHER": "10:100", "NEXUS_PROFILE_DESKTOP": str(binary)}


def test_managed_desktop_excludes_other_sibling(tmp_path):
    env = fixture(tmp_path)
    result = processes.observe(tmp_path, backend_pid=20, env=env)
    assert result["backend"]["processes"] == 1
    assert result["desktop_state"] == "observed"
    assert result["desktop"] == {"processes": 2, "fds": 2,
                                  "rss_bytes": 20*os.sysconf("SC_PAGE_SIZE")}


@pytest.mark.parametrize("value", ["10:99", "40:400", "bad"])
def test_reused_or_unrelated_launcher_rejected(tmp_path, value):
    env = fixture(tmp_path)
    env["NEXUS_PROFILE_LAUNCHER"] = value
    result = processes.observe(tmp_path, backend_pid=20, env=env)
    assert result["desktop"] is None
    assert result["desktop_state"] == "unavailable"


def test_changed_child_relationship_rejects_partial_tree(tmp_path):
    env = fixture(tmp_path)
    stat = tmp_path/"31/stat"
    fields = stat.read_text().rsplit(")", 1)[1].split()
    fields[1] = "40"
    stat.write_text("31 (synthetic process) "+" ".join(fields))
    result = processes.observe(tmp_path, backend_pid=20, env=env)
    assert result["desktop"] is None


def test_budget_exhaustion_is_not_zero(tmp_path, monkeypatch):
    env = fixture(tmp_path)
    monkeypatch.setattr(processes, "MAX_PROCESSES", 1)
    result = processes.observe(tmp_path, backend_pid=20, env=env)
    assert result["desktop"] is None
    assert result["backend"]["processes"] == 1


def test_unmanaged_never_inspects_siblings(tmp_path):
    fixture(tmp_path)
    result = processes.observe(tmp_path, backend_pid=20, env={})
    assert result["desktop"] is None
    assert result["desktop_state"] == "not_managed"
