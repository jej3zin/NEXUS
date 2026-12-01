"""Short-lived application availability veto; never grants execution authority.

The application UID can withhold availability, but cannot approve a job.
Tickets are advisory from that UID, not authentication of human intent.
"""
import asyncio
from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3
from threading import Lock
from time import monotonic
from uuid import uuid4

DISABLED = b'0' * 64
TTL = 6.0
INTERVAL = 2.0


class AvailabilityGate:
    def __init__(self):
        self.lock = Lock()
        self.token = None
        self.generation = 0
        self.deadline = 0.0

    def _expire(self, now):
        if self.token is not None and now >= self.deadline:
            self.token = None
            self.generation += 1

    def update(self, token):
        if not isinstance(token, bytes) or not re.fullmatch(b'[0-9a-f]{64}', token):
            raise ValueError('Invalid availability signal')
        with self.lock:
            now = monotonic()
            self._expire(now)
            value = None if token == DISABLED else token
            if value != self.token:
                self.generation += 1
            self.token = value
            self.deadline = now + TTL if value is not None else 0.0

    def require(self, generation=None):
        with self.lock:
            self._expire(monotonic())
            if self.token is None or (generation is not None and self.generation != generation):
                raise PermissionError('Application availability revoked')
            return self.generation

    def cancelled(self, generation):
        try:
            self.require(generation)
        except PermissionError:
            return True
        return False


def availability_token(path, nonce):
    """Read one consistent preference/stop snapshot, without changing the DB."""
    path = Path(path).resolve()
    marker = path.with_name(path.name + '.guardian-stop')
    if os.path.lexists(marker):
        return DISABLED
    try:
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=0.5)) as db:
            db.execute('BEGIN')
            if db.execute('SELECT stopped FROM guardian_state WHERE id=1').fetchone() != (0,):
                return DISABLED
            if db.execute("SELECT 1 FROM agent_availability WHERE enabled=0 AND ((kind='area' AND name='coding') OR (kind='agent' AND name='developer'))").fetchone():
                return DISABLED
            row = db.execute("SELECT revision FROM agent_availability_epoch WHERE agent='developer'").fetchone()
            generation = db.execute("SELECT COALESCE(MAX(id),0) FROM guardian_audit WHERE action='guardian.stop' AND decision='allow'").fetchone()[0]
        if os.path.lexists(marker):
            return DISABLED
        return sha256(f'{nonce}:{row[0] if row else 0}:{generation}'.encode('ascii')).hexdigest().encode('ascii')
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return DISABLED


async def watch_availability(path, publish_status):
    from nexus.selfdev_startup_bridge import send_availability, request_startup
    nonce = uuid4().hex
    attempted = False
    try:
        while True:
            token = await asyncio.to_thread(availability_token, path, nonce)
            acknowledged = await send_availability(token)
            if token == DISABLED:
                publish_status('disabled')
            elif not acknowledged:
                publish_status('unavailable')
            elif not attempted:
                attempted = True
                publish_status(await request_startup())
            await asyncio.sleep(INTERVAL)
    finally:
        # Lost connection is also handled by expiry in the independent daemon.
        await send_availability(DISABLED)
