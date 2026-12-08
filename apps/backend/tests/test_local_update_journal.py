import os
import sqlite3
from contextlib import closing
import pytest

from nexus.local_update_journal import UpdateJournal
from nexus.local_update_policy import Candidate
from nexus.local_update_status import recent_events

C = Candidate("a" * 40, "b" * 40)


def test_journal_matches_existing_status_reader(tmp_path):
    path = tmp_path / "events.db"
    journal = UpdateJournal(path)
    journal.record(C, "approved", "user")
    journal.record(C, "backup_created", "nexus")
    journal.record(C, "rolled_back", "nexus")
    assert path.stat().st_mode & 0o777 == 0o600
    assert [x["event"] for x in journal.recent()] == ["rolled_back", "backup_created", "approved"]
    assert recent_events(tmp_path) == journal.recent()
    assert UpdateJournal(path).recent() == journal.recent()
    with pytest.raises(ValueError):
        journal.record(C, "invalid", "user")


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "public"])
def test_unsafe_journal_denied(tmp_path, kind):
    path = tmp_path / "events.db"
    journal = UpdateJournal(path)
    journal.record(C, "approved", "user")
    if kind == "symlink":
        original = path.with_name("original")
        path.rename(original)
        path.symlink_to(original)
    elif kind == "hardlink":
        os.link(path, path.with_name("alias"))
    else:
        path.chmod(0o644)
    with pytest.raises(PermissionError):
        journal.record(C, "deployed", "nexus")
    with pytest.raises(PermissionError):
        UpdateJournal(path)


def test_existing_writer_refuses_unexpected_trigger(tmp_path):
    path = tmp_path / "events.db"
    journal = UpdateJournal(path)
    journal.record(C, "approved", "user")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TRIGGER unexpected AFTER INSERT ON local_update_events BEGIN DELETE FROM local_update_events; END")
    before = path.read_bytes()
    with pytest.raises(sqlite3.DatabaseError):
        journal.record(C, "deployed", "nexus")
    with pytest.raises(sqlite3.DatabaseError):
        UpdateJournal(path)
    assert path.read_bytes() == before
