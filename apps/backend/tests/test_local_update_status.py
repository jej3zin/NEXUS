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
