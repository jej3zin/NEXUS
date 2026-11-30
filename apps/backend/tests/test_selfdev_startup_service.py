from uuid import uuid4

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.selfdev_startup import CHECKS
from nexus.selfdev_startup_runner import ACTION
from nexus.selfdev_startup_service import READ_ACTION, StartupService

REV = "a" * 40


@pytest.fixture
def setup(tmp_path):
    database = tmp_path / "startup.db"
    database.touch(mode=0o600)
    guardian = RuntimeGuardian(tmp_path / "guardian.db", Policy(allowed=frozenset({
        ACTION, READ_ACTION, "guardian.stop", "guardian.resume",
    })))
    calls = []
    service = StartupService(guardian, storage=tmp_path, check_boundary=lambda: calls.append(True))
    return service, guardian, calls


def checks():
    return {key: lambda: "passed" for key in CHECKS}


def test_real_guardian_and_audit(setup):
    service, guardian, calls = setup
    result = service.validate(str(uuid4()), REV, checks())
    assert result["state"] == "passed"
    assert service.recent_results() == [result]
    assert len(calls) >= 15
    assert any(row["action"] == ACTION and row["decision"] == "allow" for row in guardian.audit())


def test_denied_before_journal_write(setup):
    service, guardian, _ = setup
    guardian.policy = Policy()
    with pytest.raises(PermissionError):
        service.validate(str(uuid4()), REV, checks())
    assert service.database.stat().st_size == 0
    with pytest.raises(PermissionError):
        service.recent_results()


def test_stop_and_resume_during_check(setup):
    service, guardian, _ = setup
    def stop():
        guardian.set_stopped(True)
        guardian.set_stopped(False)
        return "passed"
    plan = checks()
    plan["integrity"] = stop
    result = service.validate(str(uuid4()), REV, plan)
    assert result["state"] == "blocked"
    assert result["checks"] == {"integrity": "passed"}


def test_missing_database_not_created(setup):
    service, _, _ = setup
    service.database.unlink()
    with pytest.raises(FileNotFoundError):
        service.validate(str(uuid4()), REV, checks())
    assert not service.database.exists()


def test_unsafe_sidecar(setup):
    service, _, _ = setup
    sidecar = service.database.with_name("startup.db-wal")
    sidecar.symlink_to(service.database)
    with pytest.raises(PermissionError):
        service.validate(str(uuid4()), REV, checks())


def test_boundary_revoked(setup):
    service, _, _ = setup
    def revoke():
        def deny():
            raise PermissionError("boundary revoked")
        service.check_boundary = deny
        return "passed"
    plan = checks()
    plan["integrity"] = revoke
    with pytest.raises(PermissionError, match="boundary revoked"):
        service.validate(str(uuid4()), REV, plan)
    from nexus.selfdev_startup import StartupJournal
    assert StartupJournal(service.database, initialize=False).running()["checks"] == {}
    with pytest.raises(PermissionError):
        service.recent_results()


def test_read_only_does_not_initialize(setup):
    import sqlite3
    service, _, _ = setup
    with pytest.raises(sqlite3.OperationalError):
        service.recent_results()
    assert service.database.stat().st_size == 0


@pytest.mark.parametrize("changed,expected", [(False, "incomplete"), (True, "failed")])
def test_validate_sources_real_files(setup, tmp_path, changed, expected):
    from hashlib import sha256
    service, _, _ = setup
    root = tmp_path / "source"
    target = root / "apps/backend/nexus/main.py"
    target.parent.mkdir(parents=True)
    original = b"raise RuntimeError('must not execute')"
    target.write_bytes(b"modified" if changed else original)
    result = service.validate_sources(str(uuid4()), REV, root=root,
                                      manifest={"apps/backend/nexus/main.py": sha256(original).hexdigest()})
    assert result["state"] == expected
    assert result["checks"]["integrity"] == ("failed" if changed else "unavailable")
    assert all(result["checks"][key] == "unavailable" for key in CHECKS if key != "integrity")
    assert service.recent_results() == [result]


def test_source_validation_denied(setup, tmp_path):
    service, guardian, _ = setup
    guardian.policy = Policy()
    with pytest.raises(PermissionError):
        service.validate_sources(str(uuid4()), REV, root=tmp_path, manifest={})
    assert service.database.stat().st_size == 0


def test_external_stop_blocks_new_session(setup):
    service, guardian, _ = setup
    other = RuntimeGuardian(guardian.path, guardian.policy)
    other.set_stopped(True)
    with pytest.raises(PermissionError):
        service.validate(str(uuid4()), REV, checks())
    assert service.database.stat().st_size == 0


def test_external_stop_resume_invalidates_active_session(setup):
    service, guardian, _ = setup
    other = RuntimeGuardian(guardian.path, guardian.policy)
    def stop():
        other.set_stopped(True)
        other.set_stopped(False)
        return "passed"
    plan = checks()
    plan["integrity"] = stop
    result = service.validate(str(uuid4()), REV, plan)
    assert result["state"] == "blocked"
    assert result["checks"] == {"integrity": "passed"}


def test_persistent_stop_without_marker(setup):
    import sqlite3
    service, guardian, _ = setup
    with sqlite3.connect(guardian.path) as db:
        db.execute("UPDATE guardian_state SET stopped=1 WHERE id=1")
    with pytest.raises(PermissionError):
        service.validate(str(uuid4()), REV, checks())


def test_missing_stop_state_fails_closed(setup):
    import sqlite3
    service, guardian, _ = setup
    with sqlite3.connect(guardian.path) as db:
        db.execute("DELETE FROM guardian_state")
    with pytest.raises(PermissionError):
        service.validate(str(uuid4()), REV, checks())
