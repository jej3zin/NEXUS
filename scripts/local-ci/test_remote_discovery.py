"""Remote discovery admission, identity, and cancellation: no real network."""
import importlib.util
import http.client
import multiprocessing
from pathlib import Path
import subprocess
import time

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("remote_discovery", HERE / "remote-discovery.py")
remote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(remote)

from nexus.guardian import Policy
from nexus.guardian_storage import provision_guardian, open_guardian
from nexus.schema import initialize_schema
from nexus.local_update_status import monitor_status, recent_events

BASE, HEAD = "a" * 40, "b" * 40


def ref(sha=HEAD):
    return {"ref": "refs/heads/master", "object": {"type": "commit", "sha": sha}}


def comparison():
    return {"status": "ahead", "base_commit": {"sha": BASE},
            "merge_base_commit": {"sha": BASE}, "ahead_by": 1, "behind_by": 0}


def test_remote_identity_pins_comparison():
    calls = []

    def read(path):
        calls.append(path)
        return ref() if path == remote.REF else comparison()

    assert remote.remote_identity(BASE, read=read) == HEAD
    assert calls == [remote.REF, remote.REPO + "/compare/" + BASE + "..." + HEAD + "?per_page=1"]


def test_unchanged_remote_uses_one_read():
    def read(path):
        assert path == remote.REF
        return ref(BASE)
    assert remote.remote_identity(BASE, read=read) == BASE


@pytest.mark.parametrize("field,value", [
    ("status", "diverged"), ("behind_by", 1), ("ahead_by", True),
    ("merge_base_commit", {"sha": HEAD}), ("base_commit", {"sha": HEAD}),
])
def test_remote_ancestry_fails_closed(field, value):
    def read(path):
        return ref() if path == remote.REF else dict(comparison(), **{field: value})
    with pytest.raises(ValueError):
        remote.remote_identity(BASE, read=read)


def test_reject_arbitrary_request_path(monkeypatch):
    monkeypatch.setattr(http.client, "HTTPSConnection", lambda *a, **k: pytest.fail("unexpected request"))
    with pytest.raises(ValueError):
        remote.request_json("/repos/other/project")


def test_no_redirect_or_oversized_response(monkeypatch):
    class Response:
        status = 302

        def read(self, size):
            assert size == remote.MAX_BODY + 1
            return b"x" * size

    class Connection:
        def __init__(self, host, **kwargs):
            assert host == remote.HOST and kwargs["timeout"] == 5

        def request(self, method, path, headers):
            assert method == "GET" and path == remote.REF
            assert "Authorization" not in headers

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    with pytest.raises(RuntimeError):
        remote.request_json(remote.REF)
    Response.status = 200
    with pytest.raises(ValueError, match="budget"):
        remote.request_json(remote.REF)


@pytest.fixture
def profile(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.run(["/usr/bin/git", "-C", str(repo),
            "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
            check=True, capture_output=True, text=True).stdout.strip()

    git("init")
    git("commit", "--allow-empty", "-m", "base")
    git("update-ref", "refs/remotes/origin/master", "HEAD")
    config = tmp_path / "config"
    config.mkdir(mode=0o700)
    (config / "allow-network").touch(mode=0o600)
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    source = tmp_path / "source"
    security = tmp_path / "security"
    source.mkdir(mode=0o700)
    security.mkdir(mode=0o700)
    db = source / "nexus.db"
    initialize_schema(db)
    owner = provision_guardian(security, db, Policy(
        allowed=frozenset({"guardian.stop", "guardian.resume"})), confirmed_quiesced=True)
    owner.set_stopped(False)
    guardian = open_guardian(security, Policy(allowed=frozenset({remote.PUBLISH}),
        approval_required=frozenset({remote.ACTION})))
    return repo, config, state, owner, guardian, git


def run(profile, transport, confirmed=True):
    repo, config, state, owner, guardian, git = profile
    return remote.discover(repo, state / "remote-status.json", config, guardian,
                           confirmed=confirmed, transport=transport)


def test_requires_confirmation_and_marker(profile):
    def denied(*args):
        pytest.fail("network must not be invoked")

    with pytest.raises(PermissionError):
        run(profile, denied, confirmed=False)
    (profile[1] / "allow-network").unlink()
    assert run(profile, denied) == 0
    assert monitor_status(profile[2], remote=True)["state"] == "network_denied"


def test_remote_report_and_journal_preserve_checkout(profile):
    repo, config, state, owner, guardian, git = profile
    base = git("rev-parse", "HEAD")

    def transport(value, check):
        assert value == base
        check()
        return HEAD

    assert run(profile, transport) == 0
    report = monitor_status(state, remote=True)
    assert report["head_sha"] == HEAD and report["network_requested"]
    assert report["state"] == "review_required"
    assert git("rev-parse", "refs/remotes/origin/master") == base
    assert git("rev-parse", "HEAD") == base
    assert len(recent_events(state)) == 1
    assert not guardian.approvals


@pytest.mark.parametrize("revocation", ["stop", "stop_resume", "marker", "mode", "policy_deny", "policy_allow"])
def test_revocation_discards_remote_result(profile, revocation):
    repo, config, state, owner, guardian, git = profile

    def transport(base, check):
        if revocation in ("stop", "stop_resume"):
            owner.set_stopped(True)
            if revocation == "stop_resume":
                owner.set_stopped(False)
        elif revocation == "marker":
            (config / "allow-network").unlink()
        elif revocation == "mode":
            (config / "mode").write_text("disabled")
        else:
            with guardian.lock:
                guardian.policy = Policy(allowed=frozenset({remote.PUBLISH, remote.ACTION})
                                         if revocation == "policy_allow" else frozenset({remote.PUBLISH}))
        return HEAD

    assert run(profile, transport) == 1
    assert monitor_status(state, remote=True)["state"] == "blocked"
    assert not recent_events(state)


def slow_worker(connection, base):
    time.sleep(30)


def test_worker_deadline_terminates_child():
    children = {p.pid for p in multiprocessing.active_children()}
    with pytest.raises(TimeoutError):
        remote.observe(BASE, lambda: None, timeout=0.3, target=slow_worker)
    assert {p.pid for p in multiprocessing.active_children()} == children


def test_worker_revocation_terminates_child():
    children = {p.pid for p in multiprocessing.active_children()}
    count = 0

    def check():
        nonlocal count
        count += 1
        if count >= 3:
            raise PermissionError("revoked")

    with pytest.raises(PermissionError, match="revoked"):
        remote.observe(BASE, check, target=slow_worker)
    assert {p.pid for p in multiprocessing.active_children()} == children


def spawn_success_worker(connection, base):
    assert multiprocessing.get_start_method() == "spawn"
    connection.send(("ok", HEAD))
    connection.close()


def test_worker_uses_spawn_and_returns_identity():
    children = {p.pid for p in multiprocessing.active_children()}
    assert remote.observe(BASE, lambda: None, timeout=10, target=spawn_success_worker) == HEAD
    assert {p.pid for p in multiprocessing.active_children()} == children


def test_real_worker_is_importable_for_spawn():
    import importlib
    module = importlib.import_module(remote.worker.__module__)
    assert module.worker is remote.worker
