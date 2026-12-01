"""Authenticated, read-only endpoints; no approval or execution authority."""
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, Request
import sqlite3

from nexus.intelligence import authorize
from nexus.isolation import isolation_diagnostics
from nexus.local_update_status import candidate_validation, monitor_status, recent_events, state_dir

router = APIRouter(prefix='/api/v1/local-update')


@router.get('/status')
def status(request: Request):
    authorize(request, 'guardian.read')
    root = state_dir()
    local = monitor_status(root)
    return {'local': local, 'remote': monitor_status(root, remote=True),
            'candidate_validation': candidate_validation(root, local),
            'automatic_installation_enabled': False}


@router.get('/timeline')
def timeline(request: Request, limit: int = Query(200, ge=1, le=1000), since: datetime | None = None):
    authorize(request, 'guardian.read')
    if since is not None and since.tzinfo is None:
        raise HTTPException(422, 'Timeline start requires a time zone')
    try:
        return {'days': 7, 'events': recent_events(state_dir(), limit, since=since)}
    except (OSError, sqlite3.Error):
        raise HTTPException(503, 'Local update journal unavailable')



@router.get("/isolation-probe")
def isolation_probe(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "linux.diagnostics.read")
        epoch = guardian.epoch
    diagnostic = isolation_diagnostics()
    try:
        return guardian.commit_if_current(epoch, lambda: {
            **diagnostic, "scope": "fixed_bubblewrap_probe",
        })
    except PermissionError as error:
        raise HTTPException(403, "Isolation diagnostic revoked") from error
