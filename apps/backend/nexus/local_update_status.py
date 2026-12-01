"""Read-only bridge to the independent local CI monitor and audit journal."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import stat


EVENTS = frozenset({'discovered', 'approved', 'validation_started', 'validation_failed',
                    'validation_passed', 'backup_created', 'deployed', 'rolled_back',
                    'blocked', 'cancelled'})


def state_dir() -> Path:
    # Match the installed systemd units, including installations with custom XDG paths.
    return Path.home() / '.local/state/nexus-local-ci'


def _private(path: Path, directory: bool):
    meta = path.lstat()
    valid = stat.S_ISDIR(meta.st_mode) if directory else stat.S_ISREG(meta.st_mode)
    if not valid or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise PermissionError('Unsafe local update state')


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{40}', value) is not None


def monitor_status(root: Path, remote: bool = False) -> dict:
    name = 'remote-status.json' if remote else 'status.json'
    try:
        _private(root, True)
        fd = os.open(root / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            meta = os.fstat(stream.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
                raise PermissionError('Unsafe monitor report')
            raw = stream.read(8193)
        if len(raw) > 8192:
            raise ValueError('Oversized monitor report')
        report = json.loads(raw)
        checked = datetime.fromisoformat(report['checked_at'])
        age = datetime.now(timezone.utc) - checked
        stale = age < timedelta(0) or age > timedelta(minutes=45 if remote else 20)
        result = {'state': report['state'], 'checked_at': checked.isoformat(), 'stale': stale}
        if report['state'] in {'blocked', 'disabled', 'manual_required', 'network_denied'}:
            return result
        if (report['state'] not in {'up_to_date', 'review_required'}
                or not _sha(report['base_sha']) or not _sha(report['head_sha'])
                or any(type(report[key]) is not bool for key in ('dirty', 'update_available', 'network_requested'))
                or report['network_requested'] != remote
                or report['update_available'] != (report['base_sha'] != report['head_sha'])
                or (report['state'] == 'review_required') != report['update_available']):
            raise ValueError('Invalid monitor report')
        result.update({key: report[key] for key in ('base_sha', 'head_sha', 'dirty', 'update_available', 'network_requested')})
        return result
    except FileNotFoundError:
        return {'state': 'unavailable'}
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return {'state': 'invalid'}


def recent_events(root: Path, limit: int = 200, *, since=None, candidate=None) -> list[dict]:
    path = root / 'events.db'
    try:
        _private(root, True)
        _private(path, False)
    except FileNotFoundError:
        return []
    now = datetime.now(timezone.utc)
    lower = now - timedelta(days=7) if since is None else max(now - timedelta(days=8), since)
    cutoff = lower.isoformat()
    where = 'julianday(timestamp) >= julianday(?) AND julianday(timestamp) <= julianday(?)'
    params = [cutoff, now.isoformat()]
    if candidate is not None:
        where += ' AND base_sha = ? AND head_sha = ?'
        params.extend(candidate)
    params.append(max(1, min(limit, 1000)))
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        db.row_factory = sqlite3.Row
        rows = db.execute('SELECT id,timestamp,actor,event,base_sha,head_sha FROM local_update_events '
                          f'WHERE {where} ORDER BY julianday(timestamp) DESC, id DESC LIMIT ?', params)
        return [dict(row) for row in rows if row['event'] in EVENTS and row['actor'] in {'user', 'nexus'}
                and _sha(row['base_sha']) and _sha(row['head_sha'])]


def candidate_validation(root: Path, local: dict) -> dict:
    if local['state'] != 'review_required':
        return {'state': 'no_candidate'}
    if local['stale']:
        return {'state': 'stale_monitor'}
    if local['dirty']:
        return {'state': 'dirty_worktree'}
    try:
        events = recent_events(root, candidate=(local['base_sha'], local['head_sha']))
    except (OSError, sqlite3.Error):
        return {'state': 'journal_unavailable'}
    validation_events = {'validation_started', 'validation_passed', 'validation_failed', 'blocked', 'cancelled'}
    lifecycle = [row for row in events if row['event'] in validation_events
                 and (row['actor'] == 'nexus' or row['event'] in {'blocked', 'cancelled'})]
    if not lifecycle:
        return {'state': 'no_evidence'}
    latest = lifecycle[0]
    state = latest['event']
    if state == 'validation_passed' and (
        len(lifecycle) < 2 or lifecycle[1]['event'] != 'validation_started'
    ):
        state = 'incomplete_evidence'
    return {'state': state, 'recorded_at': latest['timestamp']}
