import sqlite3

import pytest
from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.schema import initialize_schema
from nexus.specialist_evaluation import FIXTURES, history, record, score, summarize


@pytest.mark.parametrize("agent", sorted(FIXTURES))
def test_fixed_fixtures_score_exactly(agent):
    answers = [expected for _, expected in FIXTURES[agent]]
    assert score(agent, answers) == [True, True, True]
    answers[0] += " explanation"
    assert score(agent, answers) == [False, True, True]
    with pytest.raises(ValueError):
        score(agent, [])


def test_comparison_reports_regressions_not_just_totals():
    result = summarize([True, False, False], [False, True, True])
    assert result["candidate_passed"] == 2
    assert result["gains"] == 2 and result["losses"] == 1
    assert not result["better_on_suite"]
    assert summarize([True, False, False], [True, True, False])["better_on_suite"]
    assert not summarize([True], [True])["better_on_suite"]


def test_record_persists_and_rejects_revoked_profile(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "agents.run", "agents.write", "models.read", "chat.generate",
    })))
    ticket = store.controls.ticket("planner")
    args = (store, guardian, "planner", ticket, guardian.epoch,
            {"name": "a", "digest": "a" * 64}, {"name": "b", "digest": "b" * 64},
            {"temperature": 0}, [True, False, False], [True, True, False])
    result = record(*args)
    assert history(AgentTasks(path), "planner") == [result]
    assert result["model_improvement_verified"] is False
    assert history(store, "reviewer") == []
    store.controls.set("agent", "planner", False)
    store.controls.set("agent", "planner", True)
    with pytest.raises(PermissionError):
        record(*args)
    assert history(store, "planner") == [result]


def test_v5_migration_preserves_existing_tasks(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    task = AgentTasks(path).submit("planner", "Existing task")
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE specialist_evaluations")
        db.execute("UPDATE schema_version SET version=5")
    initialize_schema(path)
    store = AgentTasks(path)
    assert store.get(task["id"]) == task
    assert history(store, "planner") == []
