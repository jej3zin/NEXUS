"""Authenticated, read-only endpoints; no approval or execution authority."""
from fastapi import APIRouter, HTTPException, Query, Request
import sqlite3

from nexus.intelligence import authorize
from nexus.local_update_status import monitor_status, recent_events, state_dir

router = APIRouter(prefix='/api/v1/local-update')


@router.get('/status')
def status(request: Request):
    authorize(request, 'guardian.read')
    root = state_dir()
    result = {'local': monitor_status(root), 'remote': monitor_status(root, remote=True),
              'automatic_installation_enabled': False}
    authorize(request, 'guardian.read')
    return result


@router.get('/timeline')
def timeline(request: Request, limit: int = Query(200, ge=1, le=1000)):
    authorize(request, 'guardian.read')
    try:
        result = {'days': 7, 'events': recent_events(state_dir(), limit)}
    except (OSError, sqlite3.Error):
        raise HTTPException(503, 'Local update journal unavailable')
    authorize(request, 'guardian.read')
    return result
