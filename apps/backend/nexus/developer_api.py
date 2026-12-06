"""Authenticated managed Developer read API, never an execution or approval channel."""
from contextlib import closing, contextmanager
import hashlib
import sqlite3
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from nexus.developer_access import READ_ACTION, managed_operation

router = APIRouter(prefix="/api/v1/developer")


@contextmanager
def read_database(request):
    state = request.app.state
    try:
        with managed_operation(state.db.parent, state.core.guardian, action=READ_ACTION) as check:
            with closing(sqlite3.connect(state.db.as_uri() + "?mode=ro",
                                         uri=True, timeout=0.15)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
                check()
                yield db
                check()
    except PermissionError:
        raise HTTPException(403, "Developer access denied or revoked") from None
    except (OSError, sqlite3.Error, ValueError):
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
    return response(result)


@router.get("/records/{key}/history")
def history(key: UUID, request: Request, limit: int = Query(30, ge=1, le=100),
            offset: int = Query(0, ge=0, le=10000)):
    with read_database(request) as db:
        if db.execute("SELECT 1 FROM developer_records WHERE id=?", (str(key),)).fetchone() is None:
            raise HTTPException(404, "Unknown Developer record")
        result = page(db, """SELECT id,record_id,event,created_at FROM developer_events
                             WHERE record_id=? ORDER BY created_at DESC,id DESC""",
                      (str(key),), limit, offset)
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
