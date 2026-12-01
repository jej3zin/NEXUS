from datetime import datetime, timedelta, timezone
import logging
import os
from pathlib import Path
import re
import sqlite3
import stat
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool

from nexus.database_backup import copy_database
from nexus.guardian import Decision
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/backups")
logger = logging.getLogger(__name__)
_snapshot_lock = Lock()
MAX_SNAPSHOTS = 10
SNAPSHOT_NAME = re.compile(r"nexus-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\.db")
SCHEDULES = {"manual", "daily", "weekly"}


class BackupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool


class BackupSchedule(BackupRequest):
    mode: Literal["manual", "daily", "weekly"]


def _backup_directory(root, create=False):
    folder = root / "backups"
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    try:
        entry = folder.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(entry.st_mode) or entry.st_uid != os.getuid() or entry.st_mode & 0o077:
        raise OSError("Unsafe backup directory")
    return folder


def _list(folder):
    if folder is None:
        return []
    records = []
    for item in folder.iterdir():
        if not SNAPSHOT_NAME.fullmatch(item.name):
            continue
        try:
            entry = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(entry.st_mode) and entry.st_uid == os.getuid() and not entry.st_mode & 0o077:
            records.append({"name": item.name, "size": entry.st_size})
    records.sort(key=lambda record: record["name"], reverse=True)
    return records[:MAX_SNAPSHOTS]


def _schedule(folder):
    if folder is None:
        return "manual"
    try:
        fd = os.open(folder / "schedule", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return "manual"
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise OSError("Unsafe backup schedule")
        mode = handle.read(8).decode("ascii")
    if mode not in SCHEDULES:
        raise ValueError("Invalid backup schedule")
    return mode


def _set_schedule(folder, mode):
    with NamedTemporaryFile(dir=folder, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(mode.encode("ascii"))
            handle.flush()
            os.fsync(handle.fileno())
            temporary.replace(folder / "schedule")
        finally:
            temporary.unlink(missing_ok=True)


def _snapshot(database, guardian, epoch, name, *, mode=None):
    if not _snapshot_lock.acquire(blocking=False):
        raise BlockingIOError("A snapshot is already in progress")
    try:
        folder = _backup_directory(database.parent, create=True)
        if mode and os.path.lexists(folder / name):
            return None
        if len(_list(folder)) >= MAX_SNAPSHOTS:
            raise BlockingIOError("Snapshot limit reached")
        with TemporaryDirectory(prefix=".snapshot-", dir=folder) as stage:
            staged = Path(stage) / "snapshot.db"
            copy_database(database, staged)
            size = staged.stat().st_size

            def publish():
                if mode and _schedule(folder) != mode:
                    raise PermissionError("Backup schedule changed")
                os.link(staged, folder / name)

            guardian.commit_if_current(epoch, publish)
        return {"name": name, "size": size}
    finally:
        _snapshot_lock.release()


@router.get("")
def list_backups(request: Request):
    authorize(request, "backups.read")
    try:
        folder = _backup_directory(request.app.state.db.parent)
        return {"items": _list(folder), "schedule": _schedule(folder)}
    except (OSError, ValueError) as error:
        raise HTTPException(503, "Backup directory unavailable") from error


@router.put("/schedule")
def update_backup_schedule(body: BackupSchedule, request: Request):
    if not body.confirmed:
        raise HTTPException(403, "Explicit confirmation required")
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "backups.create")
        epoch = guardian.epoch
    try:
        folder = _backup_directory(request.app.state.db.parent, create=True)
        guardian.commit_if_current(epoch, lambda: _set_schedule(folder, body.mode))
    except PermissionError as error:
        raise HTTPException(403, "Backup scheduling authorization revoked or unsafe directory") from error
    except OSError as error:
        raise HTTPException(503, "Backup schedule unavailable") from error
    return {"schedule": body.mode}


@router.post("", status_code=201)
def create_backup(body: BackupRequest, request: Request):
    if not body.confirmed:
        raise HTTPException(403, "Explicit confirmation required")
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "backups.create")
        epoch = guardian.epoch
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    name = f"nexus-{stamp}-{uuid4().hex[:12]}.db"
    try:
        return _snapshot(request.app.state.db, guardian, epoch, name)
    except BlockingIOError as error:
        raise HTTPException(409, "Snapshot busy or limit reached") from error
    except PermissionError as error:
        raise HTTPException(403, "Snapshot authorization revoked or directory unsafe") from error
    except (OSError, sqlite3.Error, ValueError) as error:
        raise HTTPException(503, "Database snapshot unavailable") from error


def scheduled_backup(database, guardian, now=None):
    if guardian.status()["stopped"] or guardian.policy.evaluate("backups.create") != Decision.ALLOW:
        return
    try:
        folder = _backup_directory(database.parent)
        mode = _schedule(folder)
        if mode == "manual":
            return
        current = now or datetime.now(timezone.utc)
        day = current.date()
        if mode == "weekly":
            day -= timedelta(days=day.weekday())
        # A stable filename deduplicates scheduled executions across restarts.
        name = f"nexus-{day:%Y%m%d}T000000Z-{'d' if mode == 'daily' else 'e'}00000000000.db"
        if os.path.lexists(folder / name) or len(_list(folder)) >= MAX_SNAPSHOTS:
            return
        with guardian.lock:
            guardian.require("backups.create")
            epoch = guardian.epoch
        _snapshot(database, guardian, epoch, name, mode=mode)
    except (BlockingIOError, PermissionError, FileExistsError):
        return
    except (OSError, sqlite3.Error, ValueError):
        logger.warning("Scheduled backup is unavailable")
