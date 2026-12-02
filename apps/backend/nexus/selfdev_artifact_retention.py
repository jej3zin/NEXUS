"""Explicit, digest-bound retirement of old private validation logs.

Retired metadata is historical evidence, not a verifiable copy of the raw log.
No automatic deletion, filesystem cleanup, VACUUM, or agent entry point.
"""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import re

from nexus.selfdev_startup_artifacts import READ_ACTION, _digest, _validate
from nexus.selfdev_process import MAX_LOG_BYTES, ProcessReport
from nexus.selfdev_startup import TERMINAL, _session

ACTION = 'selfdev.startup.artifact.retire'
KEEP_SESSIONS = 20
MAX_BATCH = 64


def _hash(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=True).encode('ascii')).hexdigest()


def _plan(db, limit, authorize):
    if db.execute("SELECT 1 FROM selfdev_startup WHERE state='running'").fetchone():
        raise PermissionError('Validation session running')
    recent = tuple(row[0] for row in db.execute(
        "SELECT session FROM selfdev_startup WHERE ended IS NOT NULL "
        "ORDER BY ended DESC,session DESC LIMIT ?", (KEEP_SESSIONS,)))
    states = sorted(TERMINAL)
    sql = ("SELECT a.session,a.revision,a.name,a.outcome,a.returncode,a.truncated,a.digest,"
           "length(a.output) AS size,CASE WHEN length(a.output)<=? THEN a.output END AS output,"
           "s.revision AS run_revision FROM selfdev_startup_artifacts a "
           "JOIN selfdev_startup s ON s.session=a.session WHERE s.ended IS NOT NULL "
           "AND s.state IN (" + ','.join('?' for _ in states) + ')')
    if recent:
        sql += ' AND a.session NOT IN (' + ','.join('?' for _ in recent) + ')'
    sql += ' ORDER BY s.ended,a.session,a.name LIMIT ?'
    entries = []
    for row in db.execute(sql, (MAX_LOG_BYTES, *states, *recent, limit)):
        authorize()
        _session(row['session'])
        if row['revision'] != row['run_revision'] or row['truncated'] not in (0, 1):
            raise ValueError('Artifact metadata mismatch')
        report = ProcessReport(row['outcome'], row['returncode'], row['output'], bool(row['truncated']))
        _validate(row['name'], report)
        if _digest(row['session'], row['revision'], row['name'], report) != row['digest']:
            raise ValueError('Artifact digest mismatch')
        entries.append({key: row[key] for key in ('session', 'revision', 'name', 'outcome',
                       'returncode', 'truncated', 'digest', 'size')})
    plan = dict(keep_sessions=KEEP_SESSIONS, limit=limit, entries=entries,
                raw_bytes=sum(row['size'] for row in entries))
    return {**plan, 'plan_sha256': _hash(plan)}


def retire_artifacts(journal, guardian, *, limit=MAX_BATCH, expected_plan_sha256=None,
                     check=lambda: None):
    """Preview by default; an explicit matching digest permits one atomic batch.

    The trusted operator must preserve any needed raw evidence separately.
    Guardian and journal must be independently provisioned, not agent inputs.
    """
    if type(limit) is not int or not 1 <= limit <= MAX_BATCH:
        raise ValueError('Invalid retirement batch limit')
    if expected_plan_sha256 is not None and (not isinstance(expected_plan_sha256, str)
            or not re.fullmatch(r'[0-9a-f]{64}', expected_plan_sha256)):
        raise ValueError('Invalid confirmed plan digest')

    def authorize():
        check()
        guardian.require(READ_ACTION)
        guardian.require(ACTION)
        check()

    authorize()
    apply = expected_plan_sha256 is not None
    with closing(journal._connect(readonly=not apply)) as db, db:
        db.execute('BEGIN IMMEDIATE' if apply else 'BEGIN')
        plan = _plan(db, limit, authorize)
        if not apply:
            authorize()
            return {**plan, 'retired': 0, 'applied': False}
        if expected_plan_sha256 != plan['plan_sha256']:
            raise ValueError('Retirement plan changed')
        authorize()
        db.execute("""CREATE TABLE IF NOT EXISTS selfdev_startup_artifact_retired (
            session TEXT NOT NULL, revision TEXT NOT NULL, name TEXT NOT NULL,
            outcome TEXT NOT NULL, returncode INTEGER, truncated INTEGER NOT NULL,
            digest TEXT NOT NULL, size INTEGER NOT NULL, plan_sha256 TEXT NOT NULL,
            retired_at TEXT NOT NULL, PRIMARY KEY(session,name))""")
        when = datetime.now(timezone.utc).isoformat()
        for row in plan['entries']:
            authorize()
            db.execute("INSERT INTO selfdev_startup_artifact_retired VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (*[row[k] for k in ('session','revision','name','outcome','returncode',
                                           'truncated','digest','size')], expected_plan_sha256, when))
            if db.execute("DELETE FROM selfdev_startup_artifacts WHERE session=? AND name=? AND digest=?",
                          (row['session'],row['name'],row['digest'])).rowcount != 1:
                raise ValueError('Artifact changed before retirement')
        authorize()
        return {**plan, 'retired': len(plan['entries']), 'applied': True}
