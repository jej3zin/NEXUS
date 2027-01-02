"""Bounded measurements of specialist provider calls, separate from task receipts."""
from contextlib import closing, contextmanager
import logging
import sqlite3
from time import monotonic_ns

RETENTION = 2000


def _tokens(value, limit):
    return value if type(value) is int and 0 <= value <= limit else None


@contextmanager
def measure(store, task, output_limit):
    """Keep elapsed time even on a failed call. Trust only explicit provider counters."""
    input_tokens = output_tokens = None

    def observe(prompt, generated):
        nonlocal input_tokens, output_tokens
        input_tokens = _tokens(prompt, 1048576)
        output_tokens = _tokens(generated, output_limit)

    start = monotonic_ns()
    try:
        yield observe
    finally:
        elapsed = monotonic_ns() - start
        # Never derive tokens from text, budgets, error messages or tool arguments.
        # A measurement failure cannot authorize publication or mask cancellation.
        try:
            with closing(store.connect()) as db, db:
                db.execute("PRAGMA busy_timeout=150")
                from nexus.project_dot_budget import settle
                wall_us = max(1, (elapsed + 999) // 1000)
                db.execute("""INSERT INTO agent_inference_usage
                              (task_id,wall_us,input_tokens,output_tokens) VALUES (?,?,?,?)""",
                           (task, wall_us, input_tokens, output_tokens))
                settle(db, task, wall_us, input_tokens, output_tokens)
                db.execute("""DELETE FROM agent_inference_usage
                              WHERE id <= (SELECT max(id)-? FROM agent_inference_usage)""", (RETENTION,))
        except (sqlite3.Error, OSError, OverflowError):
            logging.getLogger(__name__).warning("Specialist usage measurement unavailable")


# The output time denominator only includes calls with a known output count.
# Null sums distinguish unavailable measurements from a reported zero.
_TOTALS = """
    count(*) AS calls, sum(wall_us) AS wall_us,
    count(input_tokens) AS input_samples, sum(input_tokens) AS input_tokens,
    count(output_tokens) AS output_samples, sum(output_tokens) AS output_tokens,
    sum(CASE WHEN output_tokens IS NOT NULL THEN wall_us END) AS output_us
"""


def specialist_usage(db, agent):
    row = db.execute(f"""SELECT {_TOTALS} FROM agent_inference_usage u
                        JOIN agent_tasks t ON t.id=u.task_id WHERE t.agent=?""", (agent,)).fetchone()
    return dict(row) if row["calls"] else None


def attach_usage(db, dots):
    # Capture once per task. The report may expose usage only after binding validation.
    by_id = {dot["execution_id"]: dot for dot in dots}
    if not by_id:
        return
    placeholders = ",".join("?" for _ in by_id)
    for row in db.execute(f"""SELECT task_id, {_TOTALS} FROM agent_inference_usage
                              WHERE task_id IN ({placeholders}) GROUP BY task_id""", tuple(by_id)):
        totals = dict(row)
        by_id[totals.pop("task_id")]["usage"] = totals
