from asyncio import Event, TimeoutError, to_thread, wait_for
import logging
import sqlite3
from time import monotonic

from nexus.guardian import Decision
from nexus.resources import admit

logger = logging.getLogger(__name__)


def run_due(tasks, guardian, cooldowns):
    if guardian.status()["stopped"] or guardian.policy.evaluate("agents.run") != Decision.ALLOW:
        return
    due = tasks.due_schedules()
    if not due:
        cooldowns.clear()
        return
    active = set(due)
    for entry in list(cooldowns):
        if entry not in active:
            del cooldowns[entry]

    now = monotonic()
    for entry in due:
        if cooldowns.get(entry, 0) > now:
            continue
        task, scheduled_at = entry
        if guardian.status()["stopped"]:
            return
        try:
            admit(tasks.path.parent)
        except (RuntimeError, OSError):
            return
        try:
            tasks.run(task, guardian, scheduled_for=scheduled_at)
        except (ValueError, PermissionError):
            cooldowns[entry] = monotonic() + 15
            continue
        return


async def supervise_scheduled_tasks(tasks, guardian, closing: Event):
    cooldowns = {}
    while not closing.is_set():
        try:
            await to_thread(run_due, tasks, guardian, cooldowns)
        except (sqlite3.Error, OSError):
            logger.warning("Scheduled tasks could not read local state")
        try:
            await wait_for(closing.wait(), timeout=2)
        except TimeoutError:
            continue
