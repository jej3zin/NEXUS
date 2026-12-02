"""Turn independent validation summaries into bounded, pending observations.

Only the trusted Foundation lifecycle calls this module. No raw logs, model
inference, automatic review, memory writes, repair or privilege changes.
"""
import asyncio
from contextlib import closing
from datetime import datetime, timedelta, timezone
import logging
import os
from pathlib import Path
import sqlite3
from threading import Event
from uuid import NAMESPACE_URL, uuid5

from nexus.selfdev_startup_bridge import request_reports
from nexus.selfdev_startup_summary import project_reports
from nexus.selfdev_startup import CHECKS
from nexus.selfdev_diagnostics import HINTS

PREFIX = 'selfdev:startup:'
MAX_PENDING = 20
MAX_NEW = 3
logger = logging.getLogger(__name__)


def _enabled(db):
    return db.execute("SELECT 1 FROM agent_availability WHERE enabled=0 AND "
                      "((kind='area' AND name='coding') OR (kind='agent' AND name='developer'))").fetchone() is None


def _candidates(reports, now):
    if reports is None:
        return []
    rows = project_reports(reports)
    result = []
    for row in sorted(rows, key=lambda row: (row['ended'], row['session']), reverse=True):
        ended = datetime.fromisoformat(row['ended'])
        if row['state'] != 'failed' or not now - timedelta(days=7) <= ended <= now:
            continue
        failed = [name for name in CHECKS if row['checks'].get(name) == 'failed']
        missing = [name for name in CHECKS if row['checks'].get(name) not in ('failed', 'passed')]
        identifier = str(uuid5(NAMESPACE_URL, PREFIX + row['revision'] + ':' + ','.join(failed)))
        content = (f"Observação de autovalidação da revisão {row['revision']}, sessão {row['session']}: "
                   f"o relatório registrou falha em {', '.join(failed)}. "
                   f"Verificações sem confirmação: {', '.join(missing) or 'nenhuma'}. "
                   "A causa não foi estabelecida. Reproduzir a falha em ambiente isolado, "
                   "revisar evidências e validar uma correção antes de propor promoção. "
                   "Este registro não autoriza mudanças nem comprova melhoria.")
        for name, code in sorted(row.get("diagnostics", {}).items()):
            content += f" Evidência de {name}: {code}. {HINTS[code]}"
        result.append((identifier, content, PREFIX + row['session']))
    return result


def observe_failures(path, guardian, reports, *, now=None, cancelled=lambda: False):
    """Insert at most three pending proposals; one per revision/failure pattern."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('Timezone required')
    rows = _candidates(reports, now)
    if not rows or cancelled():
        return 0
    path = Path(path).resolve()
    if Path(guardian.path).resolve() != path:
        raise PermissionError('Guardian must protect the learning database')
    # Avoid auditing the same historical failure every polling cycle.
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
        if not _enabled(db):
            return 0
        pending = db.execute("SELECT COUNT(*) FROM learning_proposals WHERE state='pending' "
                             "AND source LIKE ?", (PREFIX + '%',)).fetchone()[0]
        if pending >= MAX_PENDING or all(db.execute('SELECT 1 FROM learning_proposals WHERE id=?',
                                                    (row[0],)).fetchone() for row in rows):
            return 0
    with guardian.lock:
        guardian.require('learning.write')
        epoch = guardian.epoch
        marker = path.with_name(path.name + '.guardian-stop')
        with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=1)) as db, db:
            db.execute('BEGIN IMMEDIATE')

            def permitted():
                return (not cancelled() and guardian.epoch == epoch and not guardian.status()['stopped']
                        and not os.path.lexists(marker)
                        and db.execute('SELECT stopped FROM guardian_state WHERE id=1').fetchone() == (0,)
                        and _enabled(db))

            if not permitted():
                return 0
            pending = db.execute("SELECT COUNT(*) FROM learning_proposals WHERE state='pending' "
                                 "AND source LIKE ?", (PREFIX + '%',)).fetchone()[0]
            cap = min(MAX_NEW, max(0, MAX_PENDING - pending))
            inserted = 0
            for identifier, content, source in rows:
                if inserted >= cap:
                    break
                if not permitted():
                    raise PermissionError('Learning authorization revoked')
                inserted += db.execute("INSERT OR IGNORE INTO learning_proposals VALUES "
                                       "(?,?,?,?,?,'pending',?,NULL,NULL)",
                                       (identifier, 'experience', content, source, 0.5,
                                        now.astimezone(timezone.utc).isoformat())).rowcount
            if not permitted():
                raise PermissionError('Learning authorization revoked')
            return inserted


def _can_poll(path, guardian):
    if guardian.status()['stopped']:
        return False
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True, timeout=1)) as db:
        return _enabled(db)


async def watch_learning(path, guardian, stop: Event):
    """Poll authenticated summaries locally; never perform writes on a GET route."""
    while not stop.is_set():
        try:
            if await asyncio.to_thread(_can_poll, path, guardian):
                reports = await request_reports()
                if not stop.is_set() and reports:
                    work = asyncio.create_task(asyncio.to_thread(observe_failures, path, guardian, reports,
                                                                  cancelled=stop.is_set))
                    try:
                        await asyncio.shield(work)
                    except asyncio.CancelledError:
                        stop.set()
                        try:
                            await work
                        except (OSError, ValueError, sqlite3.Error, KeyError, TypeError):
                            pass
                        raise
        except (OSError, ValueError, sqlite3.Error, KeyError, TypeError):
            logger.debug('Startup learning observation unavailable')
        if not stop.is_set():
            await asyncio.sleep(60)
