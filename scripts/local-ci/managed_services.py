"""Trusted lifecycle controller for published releases only; no installation."""
import argparse
from contextlib import contextmanager, closing
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import time

BACKEND = 'nexus-managed-backend.service'
DESKTOP = 'nexus-managed-desktop.service'


def private(path, directory=False):
    info = path.lstat()
    check = stat.S_ISDIR if directory else stat.S_ISREG
    if (not check(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or (not directory and info.st_nlink != 1)):
        raise PermissionError('Unsafe managed path')
    return path


@contextmanager
def lifecycle_lock(root):
    private(root, True)
    fd = os.open(root / 'install.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise PermissionError('Unsafe installation lock')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def systemctl(action, *units):
    if action not in {'start', 'stop', 'is-active'} or not units or any(unit not in {BACKEND, DESKTOP} for unit in units):
        raise ValueError('Invalid service command')
    return subprocess.run(['/usr/bin/systemctl', '--user', action, *units],
                          check=action != 'is-active', timeout=45,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True)


def selected_state(root):
    if os.path.lexists(root / 'pending-install.json'):
        raise RuntimeError('Installation recovery required')
    pointer = root / 'current'
    if not pointer.is_symlink():
        raise ValueError('Missing release pointer')
    match = re.fullmatch(r'releases/([0-9a-f]{40})', os.readlink(pointer))
    if not match:
        raise ValueError('Invalid release pointer')
    sha = match.group(1)
    return sha, private(private(private(private(root / 'state', True) / sha, True) / 'nexus', True) / 'foundation', True)


def security_generation(security):
    private(security, True)
    if not security.is_absolute() or security.resolve() != security:
        raise PermissionError('Noncanonical security root')
    with private(security / 'migration.lock').open('rb') as stream:
        if stream.read(2) != b'1':
            raise PermissionError('Guardian not initialized')
    path = private(security / 'guardian.db')
    before = path.lstat()
    marker = path.with_name(path.name + '.guardian-stop')
    if os.path.lexists(marker):
        raise PermissionError('Guardian stopped by persistent marker')
    with closing(sqlite3.connect(path.absolute().as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
        db.execute('BEGIN')
        if db.execute('SELECT id,stopped FROM guardian_state').fetchall() != [(1, 0)]:
            raise PermissionError('Guardian stopped or invalid')
        generation = db.execute("SELECT COALESCE(MAX(id),0) FROM guardian_audit WHERE action IN ('guardian.stop','guardian.resume') AND decision='allow'").fetchone()[0]
    after = private(path).lstat()
    if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
        raise PermissionError('Guardian storage changed')
    if type(generation) is not int or generation < 0:
        raise PermissionError('Invalid Guardian generation')
    if os.path.lexists(marker):
        raise PermissionError('Guardian stopped by persistent marker')
    return generation


def healthy(state, sha):
    try:
        with private(state / 'api-token').open('r', encoding='ascii') as stream:
            token = stream.read(66).strip()
    except FileNotFoundError:
        return False
    if not re.fullmatch(r'[0-9a-f]{64}', token):
        raise ValueError('Invalid API token')
    connection = http.client.HTTPConnection('127.0.0.1', 8765, timeout=2)
    try:
        connection.request('GET', '/health', headers={'Authorization': 'Bearer ' + token})
        response = connection.getresponse()
        raw = response.read(4097)
        if response.status != 200 or len(raw) > 4096:
            return False
        doc = json.loads(raw)
        return isinstance(doc, dict) and doc.get('status') == 'ok' and doc.get('database') == 'ok' and doc.get('release_sha') == sha
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        connection.close()


def stop():
    systemctl('stop', DESKTOP, BACKEND)


def require_inactive(unit):
    if unit not in {BACKEND, DESKTOP}:
        raise ValueError("Unknown managed unit")
    result = subprocess.run(["/usr/bin/systemctl", "--user", "show", unit,
        "--property=ActiveState,LoadState,ControlGroup"], capture_output=True,
        text=True, check=True, timeout=15)
    fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    if fields.get("LoadState") != "loaded" or fields.get("ActiveState") != "inactive" or fields.get("ControlGroup"):
        raise RuntimeError("Managed service not conclusively quiescent: " + unit)


def start(root, security, *, desktop=True, timeout=30):
    with lifecycle_lock(root):
        start_locked(root, security, desktop=desktop, timeout=timeout)


def start_locked(root, security, *, desktop=True, timeout=30,
                 expected_generation=None, expected_sha=None):
    """Trusted caller already owns install.lock."""
    sha, state = selected_state(root)
    generation = security_generation(security)
    if (expected_sha is not None and sha != expected_sha) or (expected_generation is not None and generation != expected_generation):
        raise PermissionError('Startup authorization revoked')
    def check():
        if security_generation(security) != generation or selected_state(root)[0] != sha:
            raise PermissionError('Startup authorization revoked')
    # Never restart already active managed units implicitly.
    if systemctl('is-active', BACKEND).returncode == 0 or systemctl('is-active', DESKTOP).returncode == 0:
        raise RuntimeError('Managed services already active; stop them first')
    try:
        check()
        systemctl('start', BACKEND)
        deadline = time.monotonic() + timeout
        while True:
            check()
            if systemctl('is-active', BACKEND).returncode != 0:
                raise RuntimeError('Managed backend exited')
            if healthy(state, sha):
                break
            if time.monotonic() >= deadline:
                raise TimeoutError('Managed backend health check timed out')
            time.sleep(0.25)
        check()
        if desktop:
            systemctl('start', DESKTOP)
            if systemctl('is-active', DESKTOP).returncode != 0:
                raise RuntimeError('Managed desktop exited')
        check()
        if systemctl('is-active', BACKEND).returncode != 0:
            raise RuntimeError('Managed backend exited')
    except BaseException:
        stop()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('start', 'stop', 'status'))
    parser.add_argument('--backend-only', action='store_true')
    args = parser.parse_args()
    data = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share') / 'nexus'
    root = data / 'managed'
    if args.action == 'start':
        start(root, data / 'security', desktop=not args.backend_only)
    elif args.action == 'stop':
        # Emergency stop remains available even when installation holds its lock.
        stop()
    else:
        for unit in (BACKEND, DESKTOP):
            result = systemctl('is-active', unit)
            print(unit, result.stdout.strip() or 'unavailable')


if __name__ == '__main__':
    main()
