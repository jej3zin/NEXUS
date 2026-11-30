from contextlib import contextmanager
from datetime import datetime, timezone
import sqlite3
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool

from nexus.database_backup import copy_database
from nexus.intelligence import authorize
from nexus.linux_diagnostics import inventory
from nexus.resources import snapshot, gpu_snapshot

router = APIRouter(prefix="/api/v1/resources")

@router.get("/status")
def status(request: Request):
    authorize(request,"resources.read")
    return dict(snapshot(request.app.state.db.parent),gpu=gpu_snapshot())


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
    from nexus.maintenance_check import database_report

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
        if sum(1 for _ in source.parent.glob("backup-*.db")) >= 20:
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
