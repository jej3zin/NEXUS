import sqlite3
from uuid import uuid4

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.selfdev_process import MAX_LOG_BYTES, ProcessReport
from nexus.selfdev_startup import StartupJournal
from nexus import selfdev_startup_artifacts as artifacts

REV = "a" * 40


@pytest.fixture
def case(tmp_path):
    guardian = RuntimeGuardian(tmp_path / "guardian.db", Policy(allowed=frozenset({
        artifacts.WRITE_ACTION, artifacts.READ_ACTION, "guardian.stop"})))
    journal = StartupJournal(tmp_path / "startup.db")
    store = artifacts.StartupArtifacts(journal, guardian, check_storage=lambda: None)
    store.initialize()
    session = str(uuid4())
    journal.start(session, REV)
    return store, journal, guardian, session


def test_persistent_roundtrip(case):
    store, journal, guardian, session = case
    report = ProcessReport("passed", 0, b"output\x00", False)
    digest = store.record(session, REV, "python-tests", report)
    assert len(digest) == 64
    journal.finish(session, {})
    reopened = artifacts.StartupArtifacts(journal, guardian, check_storage=lambda: None)
    assert reopened.read(session, "python-tests") == report


def test_duplicate_revision_and_terminal(case):
    store, journal, _, session = case
    report = ProcessReport("failed", 1, b"failure")
    with pytest.raises(ValueError):
        store.record(session, "b" * 40, "python-tests", report)
    store.record(session, REV, "python-tests", report)
    with pytest.raises(ValueError):
        store.record(session, REV, "python-tests", ProcessReport("passed", 0))
    journal.finish(session, {})
    with pytest.raises(ValueError):
        store.record(session, REV, "vitest", report)
    assert store.read(session, "python-tests") == report


@pytest.mark.parametrize("name,report", [("shell", ProcessReport("passed", 0)),
    ("vitest", ProcessReport("passed", 1)), ("vitest", ProcessReport("passed", None)),
    ("vitest", ProcessReport("failed", 1, b"x" * (MAX_LOG_BYTES + 1))),
    ("vitest", ProcessReport("unknown")), ("vitest", ProcessReport("failed", True))])
def test_invalid_artifact(case, name, report):
    store, _, _, session = case
    with pytest.raises(ValueError):
        store.record(session, REV, name, report)


def test_tamper_detected(case):
    store, journal, _, session = case
    store.record(session, REV, "vitest", ProcessReport("failed", 1, b"real"))
    with sqlite3.connect(journal.database) as db:
        db.execute("UPDATE selfdev_startup_artifacts SET output=?", (b"fake",))
    with pytest.raises(ValueError, match="digest"):
        store.read(session, "vitest")


def test_limit(case, monkeypatch):
    store, _, _, session = case
    monkeypatch.setattr(artifacts, "MAX_RECORDS", 1)
    store.record(session, REV, "vitest", ProcessReport("failed", 1))
    with pytest.raises(ValueError, match="retention"):
        store.record(session, REV, "python-tests", ProcessReport("passed", 0))


def test_guardian_stop(case):
    store, _, guardian, session = case
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        store.record(session, REV, "vitest", ProcessReport("failed", 1))
    with pytest.raises(PermissionError):
        store.read(session, "vitest")


def test_unknown_session(case):
    store, _, _, _ = case
    with pytest.raises(KeyError):
        store.record(str(uuid4()), REV, "vitest", ProcessReport("failed", 1))
