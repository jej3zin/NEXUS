"""Startup diagnostics use disposable managed state and real release digests."""
from contextlib import contextmanager
from datetime import timedelta
import importlib.util
from pathlib import Path
from threading import Event

import pytest

from nexus import developer_startup as startup
from nexus import startup_integrity
from nexus.agent_controls import AgentControls
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile, SHA


@pytest.fixture
def prepared(profile):
    root,manager,owner,_=profile
    release=manager/"releases"/SHA
    for relative,raw,mode in [
        ("apps/backend/nexus/main.py",b"# fixture\n",0o600),
        ("apps/desktop/src-tauri/target/release/nexus-desktop",b"fixture executable",0o700),
    ]:
        path=release/relative
        path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
        path.write_bytes(raw)
        path.chmod(mode)
    approvals=manager/"approvals"
    approvals.mkdir(mode=0o700)
    receipt=approvals/(SHA+".sha256")
    receipt.write_text(startup_integrity.tree_digest(release)+"\n")
    receipt.chmod(0o600)
    guardian=open_guardian(owner.path.parent,Policy(allowed=frozenset({"developer.read","guardian.read"})))
    return root,manager,owner,guardian,release


def monitor(prepared,enabled=True):
    root,_,_,guardian,_=prepared
    return startup.StartupValidation(root,guardian,SHA,enabled=enabled)


def run(prepared):
    worker=monitor(prepared)
    worker.start()
    worker.thread.join(timeout=20)
    assert not worker.thread.is_alive()
    return worker


def test_managed_startup_exact_digest_and_database(prepared):
    worker=run(prepared)
    result=worker.report()
    assert result["state"]=="passed"
    assert result["authorization_to_execute"] is False
    assert set(result["result"]["checks"].values())=={"passed"}
    assert startup.recent(prepared[0])==[result["result"]]
    assert not prepared[3].approvals
    with pytest.raises(RuntimeError):
        worker.start()


def test_managed_awareness_is_invalidated_by_independent_guardian_epoch(prepared):
    worker=run(prepared)
    guardian=prepared[3]
    epoch=guardian.epoch
    assert worker.awareness_state(epoch)=="passed"
    # Owner control is independent of the backend/read-only observer.
    owner=prepared[2]
    owner.set_stopped(True)
    owner.set_stopped(False)
    assert guardian.epoch!=epoch
    assert worker.awareness_state(guardian.epoch)=="stale"
    assert worker.report()["authorization_to_execute"] is False


def test_digest_matches_independent_launcher(prepared):
    path=Path(__file__).resolve().parents[3]/"scripts/local-ci/release_integrity.py"
    spec=importlib.util.spec_from_file_location("trusted_integrity",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert startup_integrity.tree_digest(prepared[-1])==module.tree_digest(prepared[-1])


@pytest.mark.parametrize("change",["backend","desktop","approval"])
def test_tamper_never_passes(prepared,change):
    _,manager,_,_,release=prepared
    path={"backend":release/"apps/backend/nexus/main.py",
          "desktop":release/"apps/desktop/src-tauri/target/release/nexus-desktop",
          "approval":manager/"approvals"/(SHA+".sha256")}[change]
    path.write_bytes(b"tampered")
    result=run(prepared).report()
    assert result["state"]=="failed"
    assert result["result"]["checks"]["release_tree"]=="failed"


def test_disabled_never_checks_or_writes(prepared):
    worker=monitor(prepared,False)
    worker.start()
    assert worker.report()["state"]=="disabled"
    assert worker.thread.ident is None and not startup.recent(prepared[0])


@pytest.mark.parametrize("kind",["stop","agent","area"])
def test_revocation_never_certifies(prepared,monkeypatch,kind):
    root,_,owner,_,_=prepared
    def probe(*args):
        if kind=="stop":
            owner.set_stopped(True)
            owner.set_stopped(False)
        else:
            controls=AgentControls(root/"nexus.db")
            name="developer" if kind=="agent" else "coding"
            controls.set(kind,name,False)
            controls.set(kind,name,True)
    monkeypatch.setattr(startup,"probe",probe)
    result=run(prepared).report()
    assert result["state"]=="cancelled" and result["result"] is None
    assert startup.recent(root)==[]


def test_shutdown_cancels_in_progress(prepared,monkeypatch):
    entered=Event()
    release=Event()
    def probe(root,sha,checks,check):
        entered.set()
        assert release.wait(5)
        check()
    monkeypatch.setattr(startup,"probe",probe)
    worker=monitor(prepared)
    worker.start()
    assert entered.wait(5)
    worker.closed.set()
    release.set()
    worker.close()
    assert not worker.thread.is_alive()
    assert worker.report()["state"]=="cancelled"
    assert startup.recent(prepared[0])==[]


def test_timeout_is_incomplete_not_pass(prepared,monkeypatch):
    def probe(*args):
        raise TimeoutError("budget")
    monkeypatch.setattr(startup,"probe",probe)
    result=run(prepared).report()
    assert result["state"]=="incomplete"
    assert set(result["result"]["checks"].values())=={"incomplete"}


def test_history_retention_and_no_duplicate(prepared):
    row=run(prepared).report()["result"]
    @contextmanager
    def publication():
        yield
    with pytest.raises(ValueError,match="already recorded"):
        startup.persist(prepared[0],row,publication)
    assert startup.recent(prepared[0],startup.now()+timedelta(days=8))==[]


def test_history_is_recoverable_and_lock_transient(prepared):
    from nexus.local_update_state import inventory
    run(prepared)
    files,_=inventory(prepared[0].parents[1])
    assert "nexus/foundation/developer-startup.json" in files
    assert "nexus/foundation/.developer-startup.lock" not in files


def test_status_native_http_boundary_and_timeline(prepared,monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    from types import SimpleNamespace
    root,_,_,guardian,_=prepared
    worker=run(prepared)
    monkeypatch.setattr(app.state,"db",root/"nexus.db",raising=False)
    monkeypatch.setattr(app.state,"core",SimpleNamespace(guardian=guardian),raising=False)
    monkeypatch.setattr(app.state,"token","a"*64,raising=False)
    monkeypatch.setattr(app.state,"release_sha",SHA,raising=False)
    monkeypatch.setattr(app.state,"session_mode","offline",raising=False)
    monkeypatch.setattr(app.state,"developer_startup",worker,raising=False)
    client=TestClient(app,base_url="http://localhost")
    headers={"Authorization":"Bearer "+"a"*64}
    assert client.get("/api/v1/developer/startup").status_code==401
    result=client.get("/api/v1/developer/startup",headers=headers)
    assert result.status_code==200 and result.json()==worker.report()
    assert result.headers["cache-control"]=="no-store"
    timeline=client.get("/api/v1/home/timeline",headers=headers)
    assert timeline.status_code==200
    assert any(e["id"]=="developer-startup:"+worker.session for e in timeline.json()["events"])


@pytest.mark.parametrize("exception",[TimeoutError,PermissionError])
def test_digest_callback_is_invoked_and_propagates_cancellation(prepared,exception):
    release=prepared[-1]
    calls=[]
    expected=startup_integrity.tree_digest(release)
    def observe():
        calls.append(True)
    startup_integrity.verify_release(release,expected,observe)
    assert len(calls)>2
    def cancel():
        raise exception("cancelled")
    with pytest.raises(exception,match="cancelled"):
        startup_integrity.verify_release(release,expected,cancel)


def test_probe_stops_on_digest_timeout(prepared,monkeypatch):
    def timed_out(*args):
        raise TimeoutError("hash budget")
    monkeypatch.setattr(startup,"verify_release",timed_out)
    monkeypatch.setattr(startup,"component",lambda *a:pytest.fail("continued after timeout"))
    result=run(prepared).report()
    assert result["state"]=="incomplete"
    assert set(result["result"]["checks"].values())=={"incomplete"}


def test_revocation_at_final_context_exit_does_not_expose_success(prepared,monkeypatch):
    real=startup.managed_operation
    @contextmanager
    def final_revocation(*args,**kwargs):
        with real(*args,**kwargs) as check:
            yield check
            prepared[2].set_stopped(True)
            prepared[2].set_stopped(False)
    monkeypatch.setattr(startup,"managed_operation",final_revocation)
    worker=run(prepared)
    result=worker.report()
    assert result["state"]=="cancelled"
    assert result["result"] is None
    # The historical observation was committed before the revocation;
    # it is not current admission or an execution authorization.
    assert len(startup.recent(prepared[0]))==1


@pytest.mark.parametrize("raw",[
    b'[{"session":"a","session":"b"}]',
    b'['*9+b'0'+b']'*9,
    b'[{"state":NaN}]',
    b'[{"state":1e999}]',
])
def test_startup_rejects_ambiguous_history(prepared,raw):
    target=prepared[0]/startup.NAME
    target.write_bytes(raw)
    target.chmod(0o600)
    with pytest.raises(ValueError,match="Invalid diagnostic history JSON"):
        startup.recent(prepared[0])
    assert target.read_bytes()==raw


def test_late_startup_completion_never_passes(prepared,monkeypatch):
    ticks=[0.0]
    monkeypatch.setattr(startup,"monotonic",lambda:ticks[0])
    def probe(root,sha,checks,check):
        checks.update({key:"passed" for key in checks})
        ticks[0]=startup.BUDGET+1
    monkeypatch.setattr(startup,"probe",probe)
    row=run(prepared).report()
    assert row["state"]=="incomplete"
    assert set(row["result"]["checks"].values())=={"incomplete"}


def test_invalid_startup_types_fail_as_value_error(prepared):
    row=run(prepared).report()["result"]
    for changes in ({"state":[]},{"timestamp":None},{"checks":{**row["checks"],"database":[]}}):
        with pytest.raises(ValueError):
            startup.validate({**row,**changes})


def test_recurring_integrity_diagnostics(prepared, monkeypatch):
    root, _, _, guardian, _ = prepared

    worker = startup.StartupValidation(
        root, guardian, SHA, enabled=True, recurring=True
    )

    waits = []

    def wait(interval):
        waits.append(interval)
        return len(waits) > 1

    monkeypatch.setattr(worker.closed, "wait", wait)

    worker.start()
    worker.thread.join(timeout=20)

    assert not worker.thread.is_alive()
    assert waits == [21600, 21600]

    rows = startup.recent(root)
    assert len(rows) == 2
    assert len({row["session"] for row in rows}) == 2
    assert all(row["state"] == "passed" for row in rows)
    assert worker.report()["authorization_to_execute"] is False


def test_recurring_disabled_profile(prepared):
    worker = startup.StartupValidation(
        prepared[0], prepared[3], SHA,
        enabled=False, recurring=True
    )

    worker.start()

    assert worker.thread.ident is None
    assert worker.report()["state"] == "disabled"
    assert startup.recent(prepared[0]) == []
