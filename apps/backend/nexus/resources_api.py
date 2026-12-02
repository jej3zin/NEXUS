from time import monotonic
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from nexus.database_backup import copy_database
from nexus.intelligence import authorize
from nexus.linux_diagnostics import inventory
from nexus.maintenance_check import database_report
from nexus.resources import snapshot, gpu_snapshot

router = APIRouter(prefix="/api/v1/resources")

_gpu_lock = Lock()
_gpu_expires = 0.0
_gpu_devices = []


def recent_gpu_devices():
    global _gpu_expires, _gpu_devices
    with _gpu_lock:
        if monotonic() >= _gpu_expires:
            _gpu_devices = gpu_snapshot()
            _gpu_expires = monotonic() + 5
        return _gpu_devices


@router.get("/status")
def status(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "resources.read")
        epoch = guardian.epoch
    result = dict(snapshot(request.app.state.db.parent), gpu=recent_gpu_devices())
    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Resource read revoked")
    return result


@router.get("/linux-diagnostics")
def linux_diagnostics(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "linux.diagnostics.read")
        epoch = guardian.epoch

    try:
        result = inventory(request.app.state.db.parent)
    except NotImplementedError as error:
        raise HTTPException(501, "Linux diagnostics require Linux") from error
    except OSError as error:
        raise HTTPException(503, "Linux diagnostics unavailable") from error

    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Diagnostics revoked")
    return result


@router.get("/database-check")
def database_check(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "resources.read")
        epoch = guardian.epoch

    result = database_report(request.app.state.db)
    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Database check revoked")
    return result


_backup_lock = Lock()
_backup_name = re.compile(r"backup-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{32}\.db")
_backup_limit = 20


def snapshot_stat(path: Path) -> os.stat_result:
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
        raise FileNotFoundError(path.name)
    return info


@contextmanager
def backup_read(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "resources.read")
        epoch = guardian.epoch
    yield request.app.state.db.parent
    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Backup inspection revoked")


@router.get("/database-backups")
def list_database_backups(request: Request):
    with backup_read(request) as directory:
        items = []
        for path in sorted(directory.glob("backup-*.db"), reverse=True):
            if not _backup_name.fullmatch(path.name):
                continue
            try:
                info = snapshot_stat(path)
            except FileNotFoundError:
                continue
            items.append({"filename": path.name, "bytes": info.st_size, "modified_at": info.st_mtime})
            if len(items) == _backup_limit:
                break
    return {"items": items}


@router.get("/database-backups/{filename}/check")
def check_database_backup(request: Request, filename: str):
    with backup_read(request) as directory:
        if not _backup_name.fullmatch(filename):
            raise HTTPException(404, "Managed backup not found")
        path = directory / filename
        try:
            before = snapshot_stat(path)
            report = database_report(path, snapshot=True)
            after = snapshot_stat(path)
        except FileNotFoundError as error:
            raise HTTPException(404, "Managed backup not found") from error
        if (before.st_ino, before.st_dev, before.st_size, before.st_ctime_ns) != (
            after.st_ino, after.st_dev, after.st_size, after.st_ctime_ns
        ):
            raise HTTPException(409, "Backup changed during inspection")
    return report


class BackupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool


@router.post("/database-backup", status_code=201)
def database_backup(request: Request, body: BackupRequest):
    if not body.confirmed:
        raise HTTPException(403, "Explicit backup confirmation required")
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "maintenance.backup.create")
        epoch = guardian.epoch

    @contextmanager
    def publication():
        with guardian.lock:
            if guardian.epoch != epoch or guardian.status()["stopped"]:
                raise PermissionError("Backup revoked")
            yield

    if not _backup_lock.acquire(blocking=False):
        raise HTTPException(409, "A backup is already running")
    try:
        source = request.app.state.db
        if sum(1 for path in source.parent.glob("backup-*.db") if _backup_name.fullmatch(path.name)) >= _backup_limit:
            raise HTTPException(409, "Managed backup limit reached")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        target = source.with_name(f"backup-{stamp}-{uuid4().hex}.db")
        copy_database(source, target, publication=publication)
    except PermissionError as error:
        raise HTTPException(403, "Backup denied or revoked") from error
    except TimeoutError as error:
        raise HTTPException(504, "Backup timed out") from error
    except (OSError, sqlite3.Error, ValueError) as error:
        raise HTTPException(503, "Backup unavailable") from error
    finally:
        _backup_lock.release()
    return {"filename": target.name, "directory": str(target.parent)}


@router.post("/database-backups/{filename}/recover", status_code=201)
def prepare_database_recovery(request: Request, filename: str, body: BackupRequest):
    if not body.confirmed:
        raise HTTPException(403, "Explicit recovery confirmation required")
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "maintenance.backup.recover")
        epoch = guardian.epoch

    if not _backup_name.fullmatch(filename):
        raise HTTPException(404, "Managed backup not found")
    if not _backup_lock.acquire(blocking=False):
        raise HTTPException(409, "A snapshot operation is already running")

    try:
        directory = request.app.state.db.parent
        source = directory / filename
        target = directory / ("recovery-" + filename.removeprefix("backup-"))
        before = snapshot_stat(source)
        if sum(1 for _ in directory.glob("recovery-*.db")) >= _backup_limit:
            raise HTTPException(409, "Recovery copy limit reached")

        @contextmanager
        def publication():
            with guardian.lock:
                if guardian.epoch != epoch or guardian.status()["stopped"]:
                    raise PermissionError("Recovery revoked")
                after = snapshot_stat(source)
                if (before.st_ino, before.st_dev, before.st_size, before.st_ctime_ns) != (
                    after.st_ino, after.st_dev, after.st_size, after.st_ctime_ns
                ):
                    raise HTTPException(409, "Backup changed during recovery")
                yield

        copy_database(source, target, publication=publication, recovery_copy=True)
    except FileNotFoundError as error:
        raise HTTPException(404, "Managed backup unavailable") from error
    except FileExistsError as error:
        raise HTTPException(409, "A recovery copy already exists") from error
    except PermissionError as error:
        raise HTTPException(403, "Recovery denied or revoked") from error
    except TimeoutError as error:
        raise HTTPException(504, "Recovery timed out") from error
    except (OSError, sqlite3.Error, ValueError) as error:
        raise HTTPException(503, "Recovery copy unavailable") from error
    finally:
        _backup_lock.release()
    return {"filename": target.name, "directory": str(target.parent)}


class RetentionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keep: int = Field(strict=True, ge=1, le=_backup_limit)


class RetentionRemoval(RetentionRequest):
    filename: str = Field(min_length=59, max_length=59)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: StrictBool


def retention_plan(directory, keep, epoch):
    records = []
    for path in directory.glob("backup-*.db"):
        if not _backup_name.fullmatch(path.name):
            continue
        try:
            info = snapshot_stat(path)
        except FileNotFoundError:
            continue
        records.append((info.st_mtime_ns, path.name, info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size))
    records.sort(reverse=True)
    digest = sha256(json.dumps([keep, epoch, records], separators=(",", ":")).encode("ascii")).hexdigest()
    return {
        "revision": digest,
        "protected": [row[1] for row in records[:keep]],
        "eligible": [{"filename": row[1], "bytes": row[-1]} for row in records[keep:]],
    }


@router.post("/backup-retention/preview")
def preview_retention(request: Request, body: RetentionRequest):
    with backup_read(request) as directory:
        return retention_plan(directory, body.keep, request.app.state.core.guardian.epoch)


@router.post("/backup-retention/remove")
def remove_retained_backup(request: Request, body: RetentionRemoval):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "maintenance.backup.prune")
        epoch = guardian.epoch
        if not body.confirmed:
            raise HTTPException(403, "Explicit removal confirmation required")
    if not _backup_name.fullmatch(body.filename):
        raise HTTPException(422, "Invalid backup name")
    if not _backup_lock.acquire(blocking=False):
        raise HTTPException(409, "Another snapshot operation is running")
    try:
        directory = request.app.state.db.parent
        plan = retention_plan(directory, body.keep, epoch)
        if plan["revision"] != body.revision or not any(row["filename"] == body.filename for row in plan["eligible"]):
            raise HTTPException(409, "Retention preview changed or file protected")
        newest = directory / plan["protected"][0]
        report = database_report(newest, snapshot=True)
        if report.get("status") != "ok" or report.get("schema") != "ok":
            raise HTTPException(409, "Newest protected backup must pass verification")
        with guardian.lock:
            if guardian.epoch != epoch or guardian.status()["stopped"]:
                raise HTTPException(403, "Retention revoked")
            if retention_plan(directory, body.keep, epoch)["revision"] != body.revision:
                raise HTTPException(409, "Backups changed during verification")
            (directory / body.filename).unlink()
        return {"removed": body.filename}
    except FileNotFoundError as error:
        raise HTTPException(409, "Backup changed") from error
    except OSError as error:
        raise HTTPException(503, "Retention operation unavailable") from error
    finally:
        _backup_lock.release()
