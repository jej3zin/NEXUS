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
                    'validation_passed', 'installation_started', 'backup_created', 'deployed', 'rolled_back',
                    'blocked', 'cancelled'})


EVENT_TABLE = """CREATE TABLE IF NOT EXISTS local_update_events (
    id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, actor TEXT NOT NULL,
    event TEXT NOT NULL, base_sha TEXT NOT NULL, head_sha TEXT NOT NULL)"""


def check_event_table(db):
    """Reject views, altered layouts and triggers before reading or appending evidence."""
    row = db.execute("SELECT type,sql FROM sqlite_schema WHERE name='local_update_events'").fetchone()
    if row is None or row[0] != "table" or not isinstance(row[1], str):
        raise sqlite3.DatabaseError("Invalid update journal schema")
    def normalized(sql):
        return " ".join(sql.split()).replace(" IF NOT EXISTS ", " ", 1)
    if normalized(row[1]) != normalized(EVENT_TABLE):
        raise sqlite3.DatabaseError("Invalid update journal schema")
    if db.execute("SELECT 1 FROM sqlite_schema WHERE type='trigger' AND tbl_name='local_update_events'").fetchone():
        raise sqlite3.DatabaseError("Unexpected update journal trigger")


def state_dir() -> Path:
    # Match the installed systemd units, including installations with custom XDG paths.
    if os.environ.get("NEXUS_SESSION_MODE") and os.environ.get("XDG_STATE_HOME"):
        return Path(os.environ["XDG_STATE_HOME"]) / "nexus-local-ci"
    return Path.home() / '.local/state/nexus-local-ci'


def _private(path: Path, directory: bool):
    meta = path.lstat()
    valid = stat.S_ISDIR(meta.st_mode) if directory else stat.S_ISREG(meta.st_mode)
    if (not valid or meta.st_uid != os.getuid() or meta.st_mode & 0o077
            or (not directory and meta.st_nlink != 1)):
        raise PermissionError('Unsafe local update state')


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{40}', value) is not None


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate monitor report key")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("Nonfinite monitor report value")


def monitor_status(root: Path, remote: bool = False) -> dict:
    name = 'remote-status.json' if remote else 'status.json'
    try:
        if not root.is_absolute():
            raise ValueError("Expected absolute local CI state directory")
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(directory)
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise PermissionError("Unsafe local update state")
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(fd, 'rb') as stream:
                meta = os.fstat(stream.fileno())
                if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                        or meta.st_mode & 0o077 or meta.st_nlink != 1):
                    raise PermissionError('Unsafe monitor report')
                raw = stream.read(8193)
        finally:
            os.close(directory)
        if len(raw) > 8192:
            raise ValueError('Oversized monitor report')
        report = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if not isinstance(report, dict):
            raise ValueError("Invalid monitor report")
        checked = datetime.fromisoformat(report['checked_at'])
        if checked.tzinfo is None or checked.utcoffset() is None:
            raise ValueError("Expected timezone-aware observation")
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
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return {'state': 'invalid'}


def recent_events(root: Path, limit: int = 200) -> list[dict]:
    path = root / 'events.db'
    try:
        if not root.is_absolute() or root.resolve(strict=True) != root:
            raise PermissionError('Canonical journal directory required')
        _private(root, True)
        _private(path, False)
    except FileNotFoundError:
        return []
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('BEGIN')
        check_event_table(db)
        db.row_factory = sqlite3.Row
        rows = db.execute('SELECT id,timestamp,actor,event,base_sha,head_sha FROM local_update_events '
                          'WHERE julianday(timestamp) >= julianday(?) AND julianday(timestamp) <= julianday(?) ORDER BY id DESC LIMIT ?', (cutoff, datetime.now(timezone.utc).isoformat(), max(1, min(limit, 1000))))
        events = []
        for row in rows:
            if (type(row['id']) is not int or row['id'] <= 0
                    or not isinstance(row['timestamp'], str) or len(row['timestamp']) > 64
                    or not isinstance(row['event'], str) or row['event'] not in EVENTS
                    or not isinstance(row['actor'], str) or row['actor'] not in {'user', 'nexus'}
                    or not _sha(row['base_sha']) or not _sha(row['head_sha'])
                    or row['base_sha'] == row['head_sha']):
                continue
            try:
                checked = datetime.fromisoformat(row['timestamp'])
                if checked.tzinfo is None or checked.utcoffset() is None:
                    continue
            except (ValueError, OverflowError):
                continue
            events.append(dict(row))
        return events
