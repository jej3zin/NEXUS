"""Authenticated managed Developer metadata API, never an execution or approval channel."""
from contextlib import closing, contextmanager
import hashlib
import httpx
import logging
import sqlite3
from uuid import UUID
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from nexus.developer_access import READ_ACTION, RECORD_ACTION, managed_operation
from nexus.developer import DeveloperStore
from nexus.developer_cognition import propose
from nexus.developer_issues import issue_metadata, set_priority

router = APIRouter(prefix="/api/v1/developer")
logger = logging.getLogger(__name__)
# A short bounded wait for SQLite reader/writer contention. Do not replay
# mutations: an unconfirmed response may follow a successful commit.
DATA_BUSY_TIMEOUT = 0.75


def log_unavailable(operation, phase, error):
    # Never emit SQL, paths, request data, tokens or exception messages.
    logger.warning("Developer data unavailable operation=%s phase=%s type=%s sqlite_code=%s errno=%s",
                   operation, phase, type(error).__name__,
                   getattr(error, "sqlite_errorcode", None), getattr(error, "errno", None))


@contextmanager
def read_database(request):
    state = request.app.state
    phase = "admission"
    try:
        with managed_operation(state.db.parent, state.core.guardian, action=READ_ACTION) as check:
            check()
            phase = "read-snapshot"
            with closing(sqlite3.connect(state.db.as_uri() + "?mode=ro",
                                         uri=True, timeout=DATA_BUSY_TIMEOUT)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
                phase = "read-query"
                yield db
            # Release the read transaction before the final security checks.
            # All response data has been materialized; no result is returned
            # if availability or the Guardian generation has changed.
            phase = "final-admission"
            check()
    except PermissionError:
        raise HTTPException(403, "Developer access denied or revoked") from None
    except (OSError, sqlite3.Error, ValueError) as error:
        log_unavailable("read", phase, error)
        raise HTTPException(503, "Developer data unavailable") from None


def response(content):
    return JSONResponse(content=content, headers={"Cache-Control": "no-store"})


def page(db, sql, parameters, limit, offset):
    rows = [dict(row) for row in db.execute(sql + " LIMIT ? OFFSET ?",
                                           (*parameters, limit + 1, offset))]
    return {"items": rows[:limit], "limit": limit, "offset": offset,
            "has_more": len(rows) > limit, "authorization_to_execute": False}


@router.get("/records")
def records(request: Request, limit: int = Query(30, ge=1, le=100),
            offset: int = Query(0, ge=0, le=10000)):
    with read_database(request) as db:
        result = page(db, """SELECT d.id,d.kind,d.title,d.body,d.state,d.created_at,
                                    r.workspace,r.base_sha,r.head_sha
                             FROM developer_records d LEFT JOIN developer_review_refs r
                             ON r.record_id=d.id ORDER BY d.created_at DESC,d.id DESC""",
                      (), limit, offset)
        for row in result["items"]:
            row["issue"] = issue_metadata(db, row["id"]) if row["kind"] == "issue" else None
    return response(result)


@router.get("/records/{key}/history")
def history(key: UUID, request: Request, limit: int = Query(30, ge=1, le=100),
            offset: int = Query(0, ge=0, le=10000)):
    with read_database(request) as db:
        row = db.execute("SELECT id,kind,title,state FROM developer_records WHERE id=?", (str(key),)).fetchone()
        if row is None:
            raise HTTPException(404, "Unknown Developer record")
        result = page(db, """SELECT id,record_id,event,created_at FROM developer_events
                             WHERE record_id=? ORDER BY created_at DESC,id DESC""",
                      (str(key),), limit, offset)
        # Same guarded read snapshot as the history, not execution status.
        result["record"] = dict(row)
    return response(result)


@router.get("/runs")
def runs(request: Request, limit: int = Query(30, ge=1, le=100),
         offset: int = Query(0, ge=0, le=10000)):
    with read_database(request) as db:
        result = page(db, """SELECT id,workspace,commit_sha,manifest,state,started_at,
                                    duration_ms,exit_code,log_sha256
                             FROM developer_runs ORDER BY started_at DESC,id DESC""",
                      (), limit, offset)
    return response(result)


@router.get("/runs/{key}")
def run_detail(key: UUID, request: Request):
    with read_database(request) as db:
        row = db.execute("""SELECT id,workspace,commit_sha,manifest,state,started_at,
                                   duration_ms,exit_code,log,log_sha256
                            FROM developer_runs WHERE id=?""", (str(key),)).fetchone()
        if row is None:
            raise HTTPException(404, "Unknown Developer run")
        result = dict(row)
        log, expected = result["log"], result["log_sha256"]
        if log is None:
            if expected is not None:
                raise ValueError("Incomplete log evidence")
        elif (not isinstance(log, str) or len(log.encode("utf-8")) > 1024**2
                or hashlib.sha256(log.encode("utf-8")).hexdigest() != expected):
            raise ValueError("Invalid log evidence")
        result["log_integrity_verified"] = log is not None
        result["authorization_to_execute"] = False
    return response(result)


def endurance_view(row):
    terminal = row["terminal"]
    return {
        "run_id": row["intent"]["run_id"],
        "release_sha": row["intent"]["plan"]["release_sha"],
        "mode": row["intent"]["plan"]["mode"],
        "created_ns": row["intent"]["created_ns"],
        # An intent without a terminal receipt does not establish a live service.
        "state": terminal["state"] if terminal else "outcome_unrecorded",
        "finished_ns": terminal["finished_ns"] if terminal else None,
        "evidence": terminal["evidence"] if terminal else None,
        "evidence_sha256": terminal["evidence_sha256"] if terminal else None,
        "live_status_verified": False,
        "authorization_to_execute": False,
        "integration_allowed": False,
    }


@router.get("/endurance/reservation")
def endurance_reservation_status(request: Request):
    """Observe the reservation without reconciling it or asserting liveness."""
    from nexus.inference_reservation import reservation_status

    state = request.app.state
    root = state.db.parent
    try:
        with managed_operation(root, state.core.guardian, action=READ_ACTION) as check:
            check()
            observed = reservation_status(root.parents[3])
            check()
    except PermissionError:
        raise HTTPException(403, "G6 reservation denied or invalid") from None
    except (OSError, sqlite3.Error, ValueError, TypeError) as error:
        log_unavailable("endurance-read", "reservation", error)
        raise HTTPException(503, "G6 reservation unavailable") from None
    return response({**observed, "live_status_verified": False,
                     "intervention_required": None, "authorization_to_execute": False,
                     "integration_allowed": False})


@router.get("/endurance/runs")
def endurance_runs(request: Request):
    """Bounded recent evidence, not live service discovery."""
    from nexus.developer_endurance_ledger import recent_runs

    state = request.app.state
    root = state.db.parent
    try:
        with managed_operation(root, state.core.guardian, action=READ_ACTION) as check:
            check()
            page = recent_runs(root.parents[3], check=check)
            result = {"items": [endurance_view(row) for row in page["records"]],
                      "has_more": page["has_more"], "live_status_verified": False,
                      "authorization_to_execute": False, "integration_allowed": False}
            check()
    except PermissionError:
        raise HTTPException(403, "Developer evidence denied or invalid") from None
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError) as error:
        log_unavailable("endurance-read", "discovery", error)
        raise HTTPException(503, "G6 evidence unavailable") from None
    return response(result)


@router.get("/endurance/runs/{key}")
def endurance_run_detail(key: UUID, request: Request):
    """Read recorded G6 evidence only; no execution, approval or recovery."""
    from nexus.developer_endurance_ledger import read_run

    state = request.app.state
    root = state.db.parent
    try:
        with managed_operation(root, state.core.guardian, action=READ_ACTION) as check:
            check()
            try:
                row = read_run(root.parents[3], key.hex)
            except FileNotFoundError:
                raise HTTPException(404, "G6 record unavailable") from None
            result = endurance_view(row)
            check()
    except PermissionError:
        raise HTTPException(403, "Developer evidence denied or invalid") from None
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError) as error:
        log_unavailable("endurance-read", "record", error)
        raise HTTPException(503, "G6 evidence unavailable") from None
    return response(result)


MAX_RECORDS = 1000
MAX_EVENTS = 10000


@contextmanager
def write_database(request):
    """Short transaction guarded against stop and availability changes.

    BEGIN IMMEDIATE serializes record changes with agent preferences.
    A revocation after commit may hide the response, not undo the commit.
    """
    state = request.app.state
    guardian = state.core.guardian
    phase = "admission"
    try:
        with managed_operation(state.db.parent, guardian, action=RECORD_ACTION) as check:
            epoch = guardian.epoch
            phase = "publication-lease"
            with guardian.authorized_publication(epoch, (RECORD_ACTION,)):
                phase = "begin-write"
                with closing(sqlite3.connect(state.db.as_uri() + "?mode=rw",
                                             uri=True, timeout=DATA_BUSY_TIMEOUT)) as db, db:
                    db.row_factory = sqlite3.Row
                    db.execute("PRAGMA foreign_keys=ON")
                    db.execute("BEGIN IMMEDIATE")
                    check()
                    if db.execute("SELECT COUNT(*) FROM developer_events").fetchone()[0] >= MAX_EVENTS:
                        raise HTTPException(409, "Developer event capacity reached")
                    phase = "write-transaction"
                    yield db
                    phase = "pre-commit-admission"
                    check()
                    phase = "commit"
            phase = "final-admission"
    except PermissionError:
        raise HTTPException(403, "Developer access denied or revoked; refresh records") from None
    except (OSError, sqlite3.Error) as error:
        log_unavailable("write", phase, error)
        raise HTTPException(503, "Developer write unconfirmed; refresh records") from None
    except ValueError:
        raise HTTPException(409, "Invalid or stale Developer record; refresh records") from None


class RecordInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["issue", "review", "release"]
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(max_length=16000)


class RecordChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["open", "comment", "request_changes", "reopen"]
    expected_state: Literal["draft", "open", "changes_requested", "approved", "closed"]
    note: str = Field(max_length=16000)


@router.post("/records", status_code=201)
def create(body: RecordInput, request: Request):
    with write_database(request) as db:
        if db.execute("SELECT COUNT(*) FROM developer_records").fetchone()[0] >= MAX_RECORDS:
            raise HTTPException(409, "Developer record capacity reached")
        key = DeveloperStore.create_in(db, body.kind, body.title, body.body)
    return JSONResponse(status_code=201, headers={"Cache-Control": "no-store"},
                        content={"id": key, "state": "draft", "authorization_to_execute": False})


@router.post("/records/{key}/change")
def change(key: UUID, body: RecordChange, request: Request):
    with write_database(request) as db:
        if db.execute("SELECT 1 FROM developer_records WHERE id=?", (str(key),)).fetchone() is None:
            raise HTTPException(404, "Unknown Developer record")
        # Keep a second explicit allowlist at the boundary. No client-supplied
        # confirmation, bound refs, approved review, or closed issue authority.
        if body.action not in {"open", "comment", "request_changes", "reopen"}:
            raise HTTPException(403, "Unsupported Developer record action")
        result = DeveloperStore.change_in(db, str(key), body.action, body.note,
                                          confirmed=False, expected_state=body.expected_state)
    return response({**result, "authorization_to_execute": False})


class IssuePriority(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    priority: Literal["low", "normal", "high", "critical"]
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")


@router.post("/records/{key}/priority")
def priority(key: UUID, body: IssuePriority, request: Request):
    with write_database(request) as db:
        if db.execute("SELECT 1 FROM developer_records WHERE id=?", (str(key),)).fetchone() is None:
            raise HTTPException(404, "Unknown Developer record")
        result = set_priority(db, str(key), body.priority, body.expected_revision)
    return response(result)


@router.get("/startup")
def startup_status(request: Request):
    state = request.app.state
    try:
        state.core.guardian.require("guardian.read")
    except PermissionError:
        raise HTTPException(403, "Startup status unavailable") from None
    monitor = getattr(state, "developer_startup", None)
    if monitor is None:
        return response({"session":None,"release_sha":None,"state":"disabled",
                         "result":None,"authorization_to_execute":False})
    return response(monitor.report())


class CognitiveProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    receipt: str = Field(pattern=r"^[0-9a-f]{64}$")
    paths: list[str] = Field(min_length=1, max_length=2)
    goal: str = Field(min_length=1, max_length=1000)
    name: str = Field(min_length=1, max_length=200)
    digest: str = Field(min_length=64, max_length=71)
    confirmed: bool


@router.post("/proposals")
async def cognitive_proposal(body: CognitiveProposal, request: Request):
    state = request.app.state
    if body.confirmed is not True or getattr(state, "session_mode", None) == "private":
        raise HTTPException(403, "Explicit managed local proposal confirmation required")
    try:
        result = await propose(state.db.parent, state.core.guardian, state.model_catalog,
                               **body.model_dump())
        return response(result)
    except PermissionError:
        raise HTTPException(403, "Developer proposal denied or revoked") from None
    except (ValueError, TypeError, KeyError):
        raise HTTPException(422, "Invalid proposal scope or model output") from None
    except (OSError, sqlite3.Error, RuntimeError, httpx.HTTPError):
        raise HTTPException(503, "Local Developer proposal unavailable") from None
