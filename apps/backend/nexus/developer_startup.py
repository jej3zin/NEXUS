"""Bounded, read-only startup and periodic integrity diagnostics.

Historical reports never authorize execution, installation or promotion.
The trusted launcher remains the pre-execution release integrity boundary.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
from threading import Event, Lock, Thread
from time import monotonic

from nexus.developer_access import READ_ACTION, managed_operation
from nexus.local_credentials import private_lock
from nexus.history_evidence import read_private, parse_history
from nexus.maintenance_check import database_report
from nexus.startup_integrity import verify_release

NAME="developer-startup.json"
LOCK=".developer-startup.lock"
MAX_ROWS=64
MAX_BYTES=65536
BUDGET=15
RECHECK_INTERVAL=6*60*60
STATES={"passed","failed","incomplete"}
CHECKS={"release_tree","backend","desktop","database"}


def now():
    return datetime.now(timezone.utc)


@contextmanager
def directory(root):
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        meta=os.fstat(fd)
        if meta.st_uid!=os.getuid() or meta.st_mode & 0o077:
            raise PermissionError("Unsafe startup history directory")
        yield fd
    finally:
        os.close(fd)


def read_file(fd,name,maximum):
    return read_private(fd,name,maximum)


def validate(row):
    if (not isinstance(row,dict) or set(row)!={"session","release_sha","timestamp","state","checks"}
            or not isinstance(row["session"],str) or not re.fullmatch("[0-9a-f]{32}",row["session"])
            or not isinstance(row["release_sha"],str) or not re.fullmatch("[0-9a-f]{40}",row["release_sha"])
            or not isinstance(row["state"],str) or row["state"] not in STATES or not isinstance(row["checks"],dict)
            or set(row["checks"])!=CHECKS or any(not isinstance(v,str) or v not in STATES for v in row["checks"].values())):
        raise ValueError("Invalid startup evidence")
    if not isinstance(row["timestamp"],str):
        raise ValueError("Invalid startup timestamp")
    date=datetime.fromisoformat(row["timestamp"])
    if date.tzinfo is None:
        raise ValueError("Invalid startup timestamp")
    expected="failed" if "failed" in row["checks"].values() else (
        "passed" if all(v=="passed" for v in row["checks"].values()) else "incomplete")
    if expected!=row["state"]:
        raise ValueError("Inconsistent startup evidence")
    return date


def read_rows(fd):
    try:
        rows=parse_history(read_file(fd,NAME,MAX_BYTES))
    except FileNotFoundError:
        return []
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:
        raise ValueError("Invalid startup history")
    seen=set()
    for row in rows:
        validate(row)
        if row["session"] in seen:
            raise ValueError("Duplicate startup session")
        seen.add(row["session"])
    return rows


def recent(root, timestamp=None):
    timestamp=timestamp or now()
    with directory(root) as fd:
        return sorted([r for r in read_rows(fd) if timestamp-timedelta(days=7)<=validate(r)<=timestamp],
                      key=lambda r:r["timestamp"],reverse=True)


def persist(root,row,publication):
    date=validate(row)
    with directory(root) as fd,private_lock(fd,LOCK):
        rows=read_rows(fd)
        if any(r["session"]==row["session"] for r in rows):
            raise ValueError("Startup session already recorded")
        if any(validate(r)>date for r in rows):
            raise ValueError("Startup history clock regressed")
        rows=[r for r in rows if validate(r)>=date-timedelta(days=7)]
        raw=(json.dumps((rows+[row])[-MAX_ROWS:],sort_keys=True)+"\n").encode()
        if len(raw)>MAX_BYTES:
            raise ValueError("Startup history exceeds capacity")
        temporary=".developer-startup-"+secrets.token_hex(12)
        try:
            handle=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
            with os.fdopen(handle,"wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            with publication():
                os.replace(temporary,NAME,src_dir_fd=fd,dst_dir_fd=fd)
                os.fsync(fd)
        finally:
            try:
                os.unlink(temporary,dir_fd=fd)
            except FileNotFoundError:
                pass


def component(release,relative,executable=False):
    path=release/relative
    info=path.lstat()
    if (path.resolve(strict=True)!=path or not stat.S_ISREG(info.st_mode)
            or info.st_uid!=os.getuid() or info.st_mode & 0o022 or info.st_nlink!=1
            or (executable and not info.st_mode & 0o100)):
        raise ValueError("Invalid installed component")


def probe(root,sha,checks,check):
    manager=root.parents[3]
    release=manager/"releases"/sha
    check()
    try:
        with directory(manager/"approvals") as fd:
            expected=read_file(fd,sha+".sha256",66).decode("ascii").strip()
        verify_release(release,expected,check)
    except TimeoutError:
        raise
    except (ValueError,FileNotFoundError):
        checks["release_tree"]="failed"
    except PermissionError:
        # May represent cancellation or integrity failure. Recheck admission
        # before classifying a digest or filesystem permission error.
        check()
        checks["release_tree"]="failed"
    except OSError:
        checks["release_tree"]="incomplete"
    else:
        checks["release_tree"]="passed"
    for key,path,executable in (("backend","apps/backend/nexus/main.py",False),
                                 ("desktop","apps/desktop/src-tauri/target/release/nexus-desktop",True)):
        check()
        try:
            component(release,path,executable)
        except (ValueError,FileNotFoundError):
            checks[key]="failed"
        except OSError:
            checks[key]="incomplete"
        else:
            checks[key]="passed"
    check()
    report=database_report(root/"nexus.db")
    check()
    states={report["status"],report["schema"]}
    checks["database"]="passed" if states=={"ok"} else ("failed" if "needs_review" in states else "incomplete")


class StartupValidation:
    def __init__(self,root,guardian,release_sha,*,enabled,recurring=False):
        self.root=Path(root)
        self.recurring=recurring
        self.guardian=guardian
        self.release_sha=release_sha
        self.enabled=enabled and release_sha is not None
        self.session=secrets.token_hex(16)
        self.closed=Event()
        self.lock=Lock()
        self.state="pending" if self.enabled else "disabled"
        self.row=None
        # Ephemeral provenance for coarse chat observations only. The
        # persisted/UI report remains historical and never grants execution.
        self._awareness_epoch=None
        self._awareness_at=None
        self.thread=Thread(target=self.run_periodic,name="nexus-startup-validation",daemon=True)

    def start(self):
        if self.enabled:
            self.thread.start()

    def close(self):
        self.closed.set()
        if self.thread.ident is not None:
            self.thread.join(timeout=2)

    def report(self):
        with self.lock:
            return {"session":self.session,"release_sha":self.release_sha,
                    "state":self.state,"result":None if self.row is None else
                    {**self.row,"checks":dict(self.row["checks"])},
                    "authorization_to_execute":False}

    def awareness_state(self, epoch):
        """Observe a fixed category under the caller's diagnostic lease.

        No report/history/schema/identity read, probe, or managed admission.
        A recent completed diagnostic is never current execution readiness.
        """
        if not self.lock.acquire(blocking=False):
            return "unconfirmed"
        try:
            if self.closed.is_set():
                return "closed"
            if self.release_sha is None:
                return "unmanaged_startup"
            if not self.enabled:
                return "disabled"
            state=self.state
            if type(state) is not str:
                state="unconfirmed"
            elif state=="pending":
                state=state if self.thread.is_alive() else "worker_not_running"
            elif state=="running":
                if type(epoch) is not int or self._awareness_epoch!=epoch:
                    state="stale"
                elif not self.thread.is_alive():
                    state="worker_not_running"
            elif state=="cancelled":
                pass
            elif state in STATES:
                # An interrupted/incomplete diagnostic may have no result.
                if self._awareness_at is None or self._awareness_epoch is None:
                    state="incomplete" if state=="incomplete" else "unconfirmed"
                elif (type(epoch) is not int or self._awareness_epoch!=epoch
                      or not 0<=monotonic()-self._awareness_at<=RECHECK_INTERVAL):
                    state="stale"
            else:
                state="unconfirmed"
            return "closed" if self.closed.is_set() else state
        finally:
            self.lock.release()

    def run_periodic(self):
        self.run()
        while self.recurring and not self.closed.wait(RECHECK_INTERVAL):
            if self.closed.is_set():
                break
            with self.lock:
                self.session=secrets.token_hex(16)
                self.state="pending"
                self.row=None
                self._awareness_epoch=None
                self._awareness_at=None
            self.run()

    def run(self):
        checks={k:"incomplete" for k in CHECKS}
        deadline=monotonic()+BUDGET
        last=0.0
        try:
            with managed_operation(self.root,self.guardian,action=READ_ACTION) as admission:
                epoch=self.guardian.epoch
                with self.lock:
                    self.state="running"
                    self._awareness_epoch=epoch
                    self._awareness_at=None
                def check():
                    nonlocal last
                    if self.closed.is_set():
                        raise PermissionError("Startup cancelled")
                    current=monotonic()
                    if current>=deadline:
                        raise TimeoutError("Startup budget exhausted")
                    if current-last>=0.25:
                        admission()
                        last=current
                try:
                    probe(self.root,self.release_sha,checks,check)
                    check()
                except TimeoutError:
                    # A late completion is not a passing startup diagnostic.
                    # Retain explicit failures; do not certify late successes.
                    checks={key: "incomplete" if value=="passed" else value
                            for key,value in checks.items()}
                admission()
                if self.closed.is_set():
                    raise PermissionError("Startup cancelled")
                state="failed" if "failed" in checks.values() else ("passed" if all(v=="passed" for v in checks.values()) else "incomplete")
                row={"session":self.session,"release_sha":self.release_sha,
                     "timestamp":now().isoformat(),"state":state,"checks":checks}
                @contextmanager
                def publication():
                    with self.guardian.authorized_publication(epoch,(READ_ACTION,)):
                        admission()
                        if self.closed.is_set():
                            raise PermissionError("Startup cancelled")
                        yield
                persist(self.root,row,publication)
                admission()
            # The managed-operation context rechecks admission on exit.
            # Expose completed evidence only after that check succeeds.
            observed_at=monotonic()
            with self.lock:
                self.state=state
                self.row=row
                self._awareness_epoch=epoch
                self._awareness_at=observed_at
        except PermissionError:
            with self.lock:
                self.state="cancelled"
                self.row=None
                self._awareness_epoch=None
                self._awareness_at=None
        except (OSError,ValueError,sqlite3.Error,RuntimeError,KeyError,TypeError):
            with self.lock:
                self.state="incomplete"
                self.row=None
                self._awareness_epoch=None
                self._awareness_at=None
