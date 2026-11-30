from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from nexus.selfdev_startup import CHECKS, StartupJournal

REV = "a" * 40


@pytest.fixture
def journal(tmp_path):
    return StartupJournal(tmp_path / "journal.db")


@pytest.mark.parametrize("checks,interruption,expected", [
    (dict.fromkeys(CHECKS, "passed"), None, "passed"),
    ({"backend": "passed"}, None, "incomplete"),
    (dict.fromkeys(CHECKS, "unavailable"), None, "incomplete"),
    ({"frontend": "failed"}, None, "failed"),
    ({}, "blocked", "blocked"),
    ({}, "cancelled", "cancelled"),
    ({"security": "failed"}, "cancelled", "failed"),
])
def test_terminal_results(journal, checks, interruption, expected):
    session = str(uuid4())
    assert journal.start(session, REV)
    result = journal.finish(session, checks, interruption=interruption)
    assert result["state"] == expected
    assert result["ended"] and result["revision"] == REV
    assert StartupJournal(journal.database).get(session) == result
    assert not journal.start(session, REV)
    with pytest.raises(ValueError):
        journal.finish(session, {})


def test_concurrent_sessions(journal):
    sessions = [str(uuid4()) for _ in range(8)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        accepted = list(pool.map(lambda s: journal.start(s, REV), sessions))
    assert sum(accepted) == 1
    winner = sessions[accepted.index(True)]
    journal.finish(winner, {}, interruption="cancelled")
    assert journal.start(str(uuid4()), REV)


def test_revision_binding(journal):
    session = str(uuid4())
    journal.start(session, REV)
    with pytest.raises(ValueError):
        journal.start(session, "b" * 40)
    assert journal.get(session)["state"] == "running"


@pytest.mark.parametrize("checks", [{"unknown": "passed"}, {"backend": "ok"}, {"backend": []}, []])
def test_invalid_results(journal, checks):
    session = str(uuid4())
    journal.start(session, REV)
    with pytest.raises(ValueError):
        journal.finish(session, checks)
    assert journal.get(session)["state"] == "running"
