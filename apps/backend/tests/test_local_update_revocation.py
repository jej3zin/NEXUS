import sys
from threading import Event, Thread

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.local_update_guardian import ACTION, scope, require_validation
from nexus.local_update_policy import Candidate
from nexus.local_update_supervisor import supervise
import nexus.local_update_supervisor as supervisor


CANDIDATE = Candidate("a" * 40, "b" * 40)
POLICY = Policy(allowed=frozenset({"guardian.stop", "guardian.resume"}),
                approval_required=frozenset({ACTION}))


def test_stop_resume_invalidates_other_instance_grant(tmp_path):
    path = tmp_path / "guardian.db"
    issuer = RuntimeGuardian(path, POLICY)
    other = RuntimeGuardian(path, POLICY)
    token = issuer.approve(ACTION, scope(CANDIDATE))
    other.set_stopped(True)
    other.set_stopped(False)
    with pytest.raises(PermissionError):
        require_validation(issuer, CANDIDATE, token)
    require_validation(issuer, CANDIDATE, issuer.approve(ACTION, scope(CANDIDATE)))


def test_supervisor_detects_stop_resume_in_other_instance(tmp_path, monkeypatch):
    path = tmp_path / "guardian.db"
    issuer = RuntimeGuardian(path, POLICY)
    other = RuntimeGuardian(path, POLICY)
    started = Event()
    resumed = Event()
    children = []
    real_popen = supervisor.subprocess.Popen

    def observed_popen(*args, **kwargs):
        child = real_popen(*args, **kwargs)
        children.append(child)
        started.set()
        assert resumed.wait(5)
        return child

    def stop_resume():
        if started.wait(5):
            other.set_stopped(True)
            other.set_stopped(False)
            resumed.set()

    monkeypatch.setattr(supervisor.subprocess, "Popen", observed_popen)
    worker = Thread(target=stop_resume)
    worker.start()
    try:
        with pytest.raises(PermissionError):
            supervise(issuer, CANDIDATE, issuer.approve(ACTION, scope(CANDIDATE)),
                      (sys.executable, "-c", "import time; time.sleep(30)"), timeout=10)
    finally:
        worker.join(5)
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait()
    assert resumed.is_set()
    assert children[0].returncode != 0


def test_marker_only_stop_resume_revokes_other_instance_grant(tmp_path):
    import sqlite3
    from contextlib import closing
    path = tmp_path / "guardian.db"
    issuer = RuntimeGuardian(path, POLICY)
    other = RuntimeGuardian(path, POLICY)
    token = issuer.approve(ACTION, scope(CANDIDATE))
    generation = issuer.stop_generation()
    with closing(sqlite3.connect(path)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        other.set_stopped(True)
        assert issuer.status()["stopped"]
        assert writer.execute("SELECT stopped FROM guardian_state").fetchone() == (0,)
        writer.rollback()
    other.set_stopped(False)
    assert issuer.stop_generation() > generation
    with pytest.raises(PermissionError):
        require_validation(issuer, CANDIDATE, token)
    require_validation(issuer, CANDIDATE, issuer.approve(ACTION, scope(CANDIDATE)))
