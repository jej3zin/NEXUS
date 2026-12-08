"""Regression tests for the read-only Local CI boundary; never execute a candidate."""
from datetime import datetime, timedelta, timezone
import json
import os
import sqlite3

import pytest
from nexus.local_update_status import monitor_status, recent_events


@pytest.fixture
def root(tmp_path):
    directory = tmp_path / "state"
    directory.mkdir(mode=0o700)
    return directory


def report(root, **overrides):
    row = dict(state="review_required", base_sha="a"*40, head_sha="b"*40,
               dirty=False, update_available=True, network_requested=False,
               checked_at=datetime.now(timezone.utc).isoformat())
    row.update(overrides)
    file = root / "status.json"
    file.write_text(json.dumps(row))
    file.chmod(0o600)
    return file


def test_canonical_report_and_missing_state(root):
    assert monitor_status(root) == {"state": "unavailable"}
    assert list(root.iterdir()) == []
    report(root, ignored="not exported")
    result = monitor_status(root)
    assert result["state"] == "review_required"
    assert not result["dirty"] and not result["stale"]
    assert "ignored" not in result


@pytest.mark.parametrize("overrides", [
    {"checked_at": "2026-12-05T01:00:00"}, {"head_sha": "bad"},
    {"dirty": 0}, {"network_requested": True}, {"update_available": False},
])
def test_invalid_candidate_evidence(root, overrides):
    report(root, **overrides)
    assert monitor_status(root) == {"state": "invalid"}


@pytest.mark.parametrize("payload", [
    '{"state":"blocked","state":"disabled","checked_at":"2026-12-05T00:00:00+00:00"}',
    '{"state":"blocked","checked_at":"2026-12-05T00:00:00+00:00","metric":NaN}',
    "["*2000+"]"*2000, "[]",
])
def test_ambiguous_or_malformed_report_rejected(root, payload):
    file = root / "status.json"
    file.write_text(payload)
    file.chmod(0o600)
    assert monitor_status(root) == {"state": "invalid"}


def test_stale_and_future_reports(root):
    for offset in (-3600, 3600):
        report(root, checked_at=(datetime.now(timezone.utc)+timedelta(seconds=offset)).isoformat())
        assert monitor_status(root)["stale"]


def test_hardlinked_status_and_symlink_directory_rejected(root):
    file = report(root)
    os.link(file, root / "alias")
    assert monitor_status(root) == {"state": "invalid"}
    (root / "alias").unlink()
    alias = root.parent / "state-alias"
    alias.symlink_to(root, target_is_directory=True)
    assert monitor_status(alias) == {"state": "invalid"}
    assert monitor_status(root)["state"] == "review_required"


def test_hardlinked_journal_rejected(root):
    file = root / "events.db"
    with sqlite3.connect(file):
        pass
    file.chmod(0o600)
    os.link(file, root / "alias")
    with pytest.raises(PermissionError):
        recent_events(root)


def test_relative_state_rejected(root, monkeypatch):
    monkeypatch.chdir(root.parent)
    report(root)
    assert monitor_status(root.relative_to(root.parent)) == {"state": "invalid"}


@pytest.mark.parametrize("kind", ["view", "wrong_schema", "trigger"])
def test_reader_rejects_invalid_journal_schema(root, kind):
    from nexus.local_update_status import EVENT_TABLE
    file = root / "events.db"
    with sqlite3.connect(file) as db:
        if kind == "view":
            db.execute("CREATE VIEW local_update_events AS SELECT 1 AS id")
        elif kind == "wrong_schema":
            db.execute("CREATE TABLE local_update_events (id INTEGER)")
        else:
            db.execute(EVENT_TABLE)
            db.execute("CREATE TRIGGER unexpected AFTER INSERT ON local_update_events BEGIN DELETE FROM local_update_events; END")
    file.chmod(0o600)
    before = file.read_bytes()
    with pytest.raises(sqlite3.DatabaseError):
        recent_events(root)
    assert file.read_bytes() == before


def test_reader_filters_invalid_event_metadata(root):
    from nexus.local_update_status import EVENT_TABLE
    file = root / "events.db"
    stamp = datetime.now(timezone.utc)
    with sqlite3.connect(file) as db:
        db.execute(EVENT_TABLE)
        db.executemany("INSERT INTO local_update_events VALUES (?,?,?,?,?,?)", [
            (1, stamp.isoformat(), "user", "approved", "a"*40, "b"*40),
            (2, stamp.replace(tzinfo=None).isoformat(), "user", "approved", "a"*40, "b"*40),
            (3, stamp.isoformat(), "user", "approved", "a"*40, "a"*40),
            (4, stamp.isoformat(), "user", b"approved", "a"*40, "b"*40),
        ])
    file.chmod(0o600)
    assert [row["id"] for row in recent_events(root)] == [1]


def test_reader_rejects_noncanonical_journal_directory(root):
    alias = root.parent / "alias"
    alias.symlink_to(root, target_is_directory=True)
    with pytest.raises(PermissionError):
        recent_events(alias)
