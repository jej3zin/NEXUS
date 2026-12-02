import errno
import os
import sqlite3
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from nexus import database_backup, maintenance_plan
from nexus.main import app


def test_local_update_requires_matching_official_ref_and_ancestry(tmp_path, monkeypatch):
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Reviewer", "-c", "user.email=test@example.org",
                                        *args], cwd=tmp_path, text=True).strip()
    git("init", "-q")
    git("commit", "--allow-empty", "-qm", "baseline")
    base = git("rev-parse", "HEAD")
    git("commit", "--allow-empty", "-qm", "candidate")
    head = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/master", head)
    git("checkout", "--detach", "-q", base)
    git("remote", "add", "origin", "https://github.com/jej3zin/NEXUS.git")
    report = {"state":"review_required","base_sha":base,"head_sha":head,"dirty":False,"stale":False}
    monkeypatch.setattr(maintenance_plan,"monitor_status",lambda _: report)
    assert maintenance_plan.update_plan(tmp_path) == {"state":"review_required","base":base,"candidate":head}
    git("update-ref", "refs/remotes/origin/master", base)
    assert maintenance_plan.update_plan(tmp_path)["state"] == "changed"
    git("remote", "set-url", "origin", "https://example.org/NEXUS.git")
    assert maintenance_plan.update_plan(tmp_path)["state"] == "unexpected_origin"
    report["stale"] = True
    assert maintenance_plan.update_plan(tmp_path)["state"] == "stale"


def test_report_snapshot_lock_and_revocation(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        base = "/api/v1/resources/"
        assert client.get(base+"maintenance-report").status_code == 401
        client.headers["Authorization"] = "Bearer "+app.state.token
        report = client.get(base+"maintenance-report").json()
        assert report["backup"] is None and report["database"]["schema"] == "ok"
        locker = subprocess.Popen([sys.executable, "-c",
            "import fcntl,os,sys; fd=os.open(sys.argv[1],os.O_RDWR|os.O_CREAT,0o600); fcntl.flock(fd,fcntl.LOCK_EX); "
            "print('locked',flush=True); sys.stdin.read()", str(app.state.db.parent / ".maintenance.lock")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            assert locker.stdout.readline().strip() == "locked"
            assert client.post(base+"database-backup", json={"confirmed":True}).status_code == 409
        finally:
            locker.communicate(timeout=5)
        result = client.post(base+"database-backup", json={"confirmed":True})
        assert result.status_code == 201
        second = client.get(base+"maintenance-report", params={"session":report["session"]}).json()
        assert second["backup"] == {"filename":result.json()["filename"],"verified":True}
        app.state.core.guardian.set_stopped(True)
        app.state.core.guardian.set_stopped(False)
        assert client.get(base+"maintenance-report", params={"session":report["session"]}).status_code == 403

    with TestClient(app, base_url="http://127.0.0.1") as restarted:
        restarted.headers["Authorization"] = "Bearer "+app.state.token
        assert restarted.get(base+"maintenance-report", params={"session":report["session"]}).status_code == 403


def test_failed_or_revoked_copy_preserves_data(tmp_path, monkeypatch):
    from contextlib import closing
    from nexus.schema import initialize_schema
    src = tmp_path / "source.db"
    initialize_schema(src)
    dst = tmp_path / "backup.db"
    with pytest.raises(PermissionError):
        database_backup.copy_database(src, dst, cancelled=lambda: True)
    def disk_full(fd):
        raise OSError(errno.ENOSPC, "full")
    monkeypatch.setattr(os, "fsync", disk_full)
    with pytest.raises(OSError, match="full"):
        database_backup.copy_database(src, dst)
    assert list(tmp_path.iterdir()) == [src]
    with closing(sqlite3.connect(src)) as db:
        assert db.execute("PRAGMA quick_check").fetchone() == ("ok",)


def test_package_review_uses_local_cache_and_reports_failures(monkeypatch):
    monkeypatch.setattr(maintenance_plan.Path, "is_file", lambda self: True)
    result = subprocess.CompletedProcess([], 0, "demo 1 -> 2\n", "")
    def query(command, **options):
        assert command == ["/usr/bin/pacman", "-Qu"] and options["timeout"] > 0
        return result
    monkeypatch.setattr(maintenance_plan.subprocess, "run", query)
    assert maintenance_plan.arch_updates() == {"state":"cached", "count":1,
        "packages":[{"name":"demo","installed":"1","candidate":"2"}]}
    result.stderr = "cache unavailable"
    assert maintenance_plan.arch_updates() == {"state":"unavailable"}
    result.stderr = ""
    result.stdout = "invalid record"
    assert maintenance_plan.arch_updates() == {"state":"unavailable"}
