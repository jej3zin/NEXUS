import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from nexus.local_update_status import candidate_validation


def test_validation_is_tied_to_the_current_clean_candidate(tmp_path):
    tmp_path.chmod(0o700)
    journal = tmp_path / "events.db"
    base, head, other = "a" * 40, "b" * 40, "c" * 40
    local = {"state": "review_required", "stale": False, "dirty": False,
             "base_sha": base, "head_sha": head}
    timestamp = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()

    with closing(sqlite3.connect(journal)) as writer:
        writer.execute("CREATE TABLE local_update_events (id INTEGER PRIMARY KEY, timestamp TEXT, "
                       "actor TEXT, event TEXT, base_sha TEXT, head_sha TEXT)")
        journal.chmod(0o600)

        def event(name, start=base, end=head, actor="nexus"):
            writer.execute("INSERT INTO local_update_events(timestamp,actor,event,base_sha,head_sha) "
                           "VALUES(?,?,?,?,?)", (timestamp, actor, name, start, end))
            writer.commit()

        event("validation_started", other)
        event("validation_passed", other)
        event("validation_passed", actor="user")
        assert candidate_validation(tmp_path, local) == {"state": "no_evidence"}
        event("validation_passed")
        assert candidate_validation(tmp_path, local)["state"] == "incomplete_evidence"

        event("validation_started")
        assert candidate_validation(tmp_path, local)["state"] == "validation_started"
        event("validation_passed")
        assert candidate_validation(tmp_path, local) == {
            "state": "validation_passed", "recorded_at": timestamp,
        }
        assert candidate_validation(tmp_path, {**local, "stale": True})["state"] == "stale_monitor"
        assert candidate_validation(tmp_path, {**local, "dirty": True})["state"] == "dirty_worktree"

        event("cancelled", actor="user")
        assert candidate_validation(tmp_path, local)["state"] == "cancelled"
        journal.chmod(0o644)
        assert candidate_validation(tmp_path, local)["state"] == "journal_unavailable"
