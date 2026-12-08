from time import monotonic
from contextlib import ExitStack, contextmanager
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
from nexus.local_credentials import private_lock
from nexus.maintenance_plan import arch_updates, update_plan
from nexus.resources import snapshot, gpu_snapshot, npu_count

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
    result = dict(snapshot(request.app.state.db.parent), gpu=recent_gpu_devices(), npu=npu_count())
    with guardian.lock:
        authorize(request, "resources.read")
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


@contextmanager
def snapshot_operation(directory):
    # Serializes independent Foundation backend processes using this profile.
    with ExitStack() as stack:
        try:
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, fd)
            stack.enter_context(private_lock(fd, ".maintenance.lock"))
        except BlockingIOError as error:
            raise HTTPException(409, "Another snapshot operation is running") from error
        except OSError as error:
            raise HTTPException(503, "Snapshot lock unavailable") from error
        yield fd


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
        with guardian.authorized_publication(epoch, ("maintenance.backup.create",)):
            if not os.path.samestat(before, snapshot_stat(source)):
                raise PermissionError("Backup source changed")
            yield

    with snapshot_operation(request.app.state.db.parent):
        try:
            source = request.app.state.db
            before = snapshot_stat(source)
            if sum(1 for path in source.parent.glob("backup-*.db") if _backup_name.fullmatch(path.name)) >= _backup_limit:
                raise HTTPException(409, "Managed backup limit reached")
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            target = source.with_name(f"backup-{stamp}-{uuid4().hex}.db")
            copy_database(source, target, publication=publication,
                          independent_security=guardian.shared_control,
                          cancelled=lambda: guardian.epoch != epoch or guardian.status()["stopped"])
        except PermissionError as error:
            raise HTTPException(403, "Backup denied or revoked") from error
        except TimeoutError as error:
            raise HTTPException(504, "Backup timed out") from error
        except (OSError, sqlite3.Error, ValueError) as error:
            raise HTTPException(503, "Backup unavailable") from error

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
    with snapshot_operation(request.app.state.db.parent):
        try:
            directory = request.app.state.db.parent
            source = directory / filename
            target = directory / ("recovery-" + filename.removeprefix("backup-"))
            before = snapshot_stat(source)
            if sum(1 for _ in directory.glob("recovery-*.db")) >= _backup_limit:
                raise HTTPException(409, "Recovery copy limit reached")

            @contextmanager
            def publication():
                with guardian.authorized_publication(epoch, ("maintenance.backup.recover",)):
                    after = snapshot_stat(source)
                    if (before.st_ino, before.st_dev, before.st_size, before.st_ctime_ns) != (
                        after.st_ino, after.st_dev, after.st_size, after.st_ctime_ns
                    ):
                        raise HTTPException(409, "Backup changed during recovery")
                    yield

            copy_database(source, target, publication=publication, recovery_copy=True,
                          independent_security=guardian.shared_control,
                          cancelled=lambda: guardian.epoch != epoch or guardian.status()["stopped"])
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

    return {"filename": target.name, "directory": str(target.parent)}


class RetentionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keep: int = Field(strict=True, ge=1, le=_backup_limit)


class RetentionRemoval(RetentionRequest):
    filename: str = Field(min_length=59, max_length=59)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: StrictBool


def retention_plan(directory, keep, epoch, instance):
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
    digest = sha256(json.dumps([instance, keep, epoch, records], separators=(",", ":")).encode("ascii")).hexdigest()
    return {
        "revision": digest,
        "protected": [row[1] for row in records[:keep]],
        "eligible": [{"filename": row[1], "bytes": row[-1]} for row in records[keep:]],
    }


@router.post("/backup-retention/preview")
def preview_retention(request: Request, body: RetentionRequest):
    with backup_read(request) as directory:
        return retention_plan(directory, body.keep, request.app.state.core.guardian.epoch, request.app.state.maintenance_instance)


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
    with snapshot_operation(request.app.state.db.parent) as directory_fd:
        try:
            directory = request.app.state.db.parent
            plan = retention_plan(directory, body.keep, epoch, request.app.state.maintenance_instance)
            if plan["revision"] != body.revision or not any(row["filename"] == body.filename for row in plan["eligible"]):
                raise HTTPException(409, "Retention preview changed or file protected")
            newest = directory / plan["protected"][0]
            report = database_report(newest, snapshot=True)
            if report.get("status") != "ok" or report.get("schema") != "ok":
                raise HTTPException(409, "Newest protected backup must pass verification")
            with guardian.authorized_publication(epoch, ("maintenance.backup.prune",)):
                if retention_plan(directory, body.keep, epoch, request.app.state.maintenance_instance)["revision"] != body.revision:
                    raise HTTPException(409, "Backups changed during verification")
                os.unlink(body.filename, dir_fd=directory_fd)
                os.fsync(directory_fd)
            return {"removed": body.filename}
        except FileNotFoundError as error:
            raise HTTPException(409, "Backup changed") from error
        except PermissionError as error:
            raise HTTPException(403, "Retention denied or revoked") from error
        except OSError as error:
            raise HTTPException(503, "Retention operation unavailable") from error


@router.get("/maintenance-report")
def maintenance_report(request: Request, session: str | None = None):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        epoch = guardian.epoch
        current_session = f"{request.app.state.maintenance_instance}-{epoch}"
        if session is not None and session != current_session:
            raise HTTPException(403, "Monitoring session expired")
        for permission in ("resources.read", "linux.diagnostics.read", "guardian.read"):
            authorize(request, permission)
    directory = request.app.state.db.parent
    current = database_report(request.app.state.db)
    backups = retention_plan(directory, 1, epoch, request.app.state.maintenance_instance)["protected"]
    backup = None
    if backups:
        path = directory / backups[0]
        try:
            before = snapshot_stat(path)
            checked = database_report(path, snapshot=True)
            after = snapshot_stat(path)
            backup = {"filename": path.name, "verified": checked.get("status") == checked.get("schema") == "ok"
                      and (before.st_dev,before.st_ino,before.st_ctime_ns) == (after.st_dev,after.st_ino,after.st_ctime_ns)}
        except OSError:
            backup = {"filename": path.name, "verified": False}
    try:
        system = inventory(directory)
    except (OSError, NotImplementedError):
        system = None
    update = update_plan()
    packages = arch_updates()
    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Maintenance review revoked")
    return {"session": current_session, "checked_at": datetime.now(timezone.utc).isoformat(), "database":current, "backup":backup,
            "inventory":system, "update":update, "packages":packages}


@router.get("/operational-monitor")
def operational_monitor(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        for permission in ("resources.read", "linux.diagnostics.read"):
            authorize(request, permission)
        epoch = guardian.epoch
        report = request.app.state.operational_monitor.report()
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Operational monitor read revoked")
    return report


@router.get("/operational-history")
def operational_history(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        for permission in ("resources.read", "linux.diagnostics.read"):
            authorize(request, permission)
        epoch = guardian.epoch
    try:
        result = request.app.state.operational_monitor.history_report()
    except PermissionError as error:
        raise HTTPException(403, "Operational history revoked") from error
    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Operational history revoked")
        return result


@router.get("/operational-review")
def operational_review(request: Request):
    from nexus.operational_review import review

    guardian = request.app.state.core.guardian
    with guardian.lock:
        for permission in ("resources.read", "linux.diagnostics.read", "guardian.read"):
            authorize(request, permission)
        epoch = guardian.epoch
        observation = request.app.state.operational_monitor.report()
    result = review(observation)
    with guardian.lock:
        if (guardian.epoch != epoch or guardian.status()["stopped"]
                or any(guardian.policy.evaluate(action).value != "allow"
                       for action in ("resources.read", "linux.diagnostics.read", "guardian.read"))):
            raise HTTPException(403, "Operational review revoked")
        return result



@router.get("/operational-alerts")
def operational_alerts(request: Request):
    from nexus.operational_review import alert_snapshot

    guardian = request.app.state.core.guardian
    with guardian.lock:
        permissions = ("resources.read", "linux.diagnostics.read", "guardian.read")
        for permission in permissions:
            authorize(request, permission)
        epoch = guardian.epoch
        result = alert_snapshot(request.app.state.operational_monitor.report())
        if (guardian.epoch != epoch or guardian.status()["stopped"]
                or any(guardian.policy.evaluate(action).value != "allow" for action in permissions)):
            raise HTTPException(403, "Operational alerts revoked")
        return result



@router.get("/operational-investigation")
def operational_investigation(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        permissions = ("resources.read", "linux.diagnostics.read", "guardian.read")
        for permission in permissions:
            authorize(request, permission)
        epoch = guardian.epoch
        result = request.app.state.operational_monitor.investigation_report()
        if (guardian.epoch != epoch or guardian.status()["stopped"]
                or any(guardian.policy.evaluate(action).value != "allow" for action in permissions)):
            raise HTTPException(403, "Operational investigation revoked")
        return result



@router.get("/operational-reproduction")
def operational_reproduction(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        permissions = ("resources.read", "linux.diagnostics.read", "guardian.read")
        for permission in permissions:
            authorize(request, permission)
        epoch = guardian.epoch
        result = request.app.state.operational_monitor.reproduction_report()
        if (guardian.epoch != epoch or guardian.status()["stopped"]
                or any(guardian.policy.evaluate(action).value != "allow" for action in permissions)):
            raise HTTPException(403, "Operational reproduction revoked")
        return result


@router.get("/operational-corrections")
def operational_corrections(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        permissions = ("resources.read", "linux.diagnostics.read", "guardian.read")
        for permission in permissions:
            authorize(request, permission)
        epoch = guardian.epoch
        result = request.app.state.operational_monitor.correction_report()
        if (guardian.epoch != epoch or guardian.status()["stopped"]
                or any(guardian.policy.evaluate(action).value != "allow" for action in permissions)):
            raise HTTPException(403, "Operational correction preview revoked")
        return result
