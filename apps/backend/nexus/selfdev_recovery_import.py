"""Explicit application-side import of a reviewed maintenance archive.

The expected digest must be obtained independently by the operator. It binds
bytes, not the provenance of a report or the identity of a human. Only a
pending learning proposal is inserted; no memory, review or code changes.
"""
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
from uuid import NAMESPACE_URL, uuid5

from nexus.selfdev_recovery_records import MAX_BYTES, _source, _validate
from nexus.selfdev_learning import _enabled

PREFIX = 'selfdev:recovery:'
MAX_PENDING = 20


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate archive field')
        result[key] = value
    return result


def import_recovery(path, guardian, *, data, expected_record_sha256, proposal_id,
                    candidate_session, confirmed, cancelled=lambda: False):
    if confirmed is not True:
        raise PermissionError('Explicit archive review required')
    if (type(data) is not bytes or not 0 < len(data) <= MAX_BYTES
            or not isinstance(expected_record_sha256, str)
            or not re.fullmatch(r'[0-9a-f]{64}', expected_record_sha256)):
        raise ValueError('Invalid recovery archive or digest')
    source = _source(proposal_id, candidate_session)
    record = _validate(json.loads(data.decode('utf-8'), object_pairs_hook=_unique), source)
    if record['record_sha256'] != expected_record_sha256:
        raise ValueError('Archive differs from reviewed digest')
    draft = dict(record['draft']['proposal'])
    if not draft['content'].strip() or any(ord(c) < 32 and c not in '\n\t' for c in draft['content']):
        raise ValueError('Invalid recovery content')
    draft['content'] += f' Registro de manutenção importado sob digest conferido: {expected_record_sha256}. Origem não atestada pela aplicação.'
    if len(draft['content']) > 16000:
        raise ValueError('Recovery content exceeds learning budget')
    identifier = str(uuid5(NAMESPACE_URL, source))
    path = Path(path).resolve(strict=True)
    if Path(guardian.path).resolve(strict=True) != path:
        raise PermissionError('Guardian must protect the application learning database')
    marker = path.with_name(path.name + '.guardian-stop')
    with guardian.lock:
        epoch = guardian.epoch
        guardian.require('learning.write')
        with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=1)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('BEGIN IMMEDIATE')

            def authorize():
                stopped = db.execute('SELECT stopped FROM guardian_state WHERE id=1').fetchone()
                if (cancelled() or guardian.epoch != epoch or guardian.status()['stopped']
                        or os.path.lexists(marker) or stopped is None or stopped[0] != 0
                        or not _enabled(db)):
                    raise PermissionError('Recovery import unavailable or revoked')

            authorize()
            rows = db.execute('SELECT * FROM learning_proposals WHERE source=? OR id=? LIMIT 2',
                              (source, identifier)).fetchall()
            if rows:
                if (len(rows) != 1 or rows[0]['id'] != identifier
                        or any(rows[0][key] != draft[key] for key in draft)):
                    raise ValueError('Conflicting learning proposal')
                row = dict(rows[0])
                authorize()
                return dict(proposal=row, created=False, memory_written=False)
            pending = db.execute("SELECT COUNT(*) FROM learning_proposals WHERE state='pending' AND source LIKE ?",
                                 (PREFIX + '%',)).fetchone()[0]
            if pending >= MAX_PENDING:
                raise ValueError('Recovery learning queue capacity reached')
            db.execute("INSERT INTO learning_proposals VALUES (?,?,?,?,?,'pending',?,NULL,NULL)",
                       (identifier, draft['kind'], draft['content'], source, draft['confidence'],
                        datetime.now(timezone.utc).isoformat()))
            row = dict(db.execute('SELECT * FROM learning_proposals WHERE id=?', (identifier,)).fetchone())
            authorize()
            return dict(proposal=row, created=True, memory_written=False)
