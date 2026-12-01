from datetime import datetime, timezone
import os
import re
import sqlite3
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool

from nexus.database_backup import copy_database
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/backups")
_snapshot_lock = Lock()
MAX_SNAPSHOTS = 10
SNAPSHOT_NAME = re.compile(r"nexus-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\.db")


class BackupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool


def _backup_directory(request, create=False):
    folder = request.app.state.db.parent / "backups"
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


@router.get("")
def list_backups(request: Request):
    authorize(request, "backups.read")
    try:
        return {"items": _list(_backup_directory(request))}
    except OSError as error:
        raise HTTPException(503, "Backup directory unavailable") from error


@router.post("", status_code=201)
def create_backup(body: BackupRequest, request: Request):
    if not body.confirmed:
        raise HTTPException(403, "Explicit confirmation required")
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "backups.create")
        epoch = guardian.epoch

    if not _snapshot_lock.acquire(blocking=False):
        raise HTTPException(409, "A snapshot is already in progress")
    try:
        folder = _backup_directory(request, create=True)
        if len(_list(folder)) >= MAX_SNAPSHOTS:
            raise HTTPException(409, "Snapshot limit reached")

        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        name = f"nexus-{stamp}-{uuid4().hex[:12]}.db"
        with TemporaryDirectory(prefix=".snapshot-", dir=folder) as stage:
            staged = Path(stage) / "snapshot.db"
            copy_database(request.app.state.db, staged)
            size = staged.stat().st_size
            try:
                guardian.commit_if_current(epoch, lambda: os.link(staged, folder / name))
            except PermissionError as error:
                raise HTTPException(403, "Snapshot authorization revoked") from error
        return {"name": name, "size": size}
    except (OSError, sqlite3.Error, ValueError) as error:
        raise HTTPException(503, "Database snapshot unavailable") from error
    finally:
        _snapshot_lock.release()
