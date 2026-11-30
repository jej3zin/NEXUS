"""Authenticated access to reminders and history staged from the legacy Agenda."""

from contextlib import closing
import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request

from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/agenda")


@router.get("/imported/{kind}")
def list_imported(
    request: Request,
    kind: Literal["scheduled_jobs", "notifications"],
    after: str = Query(default="", max_length=200),
):
    authorize(request, "agenda.read")
    uri = request.app.state.db.absolute().as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("BEGIN")
            if not db.execute(
                "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='agenda_legacy_import'"
            ).fetchone():
                return {"items": [], "next": None}
            rows = db.execute(
                """SELECT legacy_id, payload FROM agenda_legacy_import
                WHERE kind=? AND legacy_id>? ORDER BY legacy_id LIMIT 51""",
                (kind, after),
            ).fetchall()
            return {
                "items": [json.loads(payload) for _, payload in rows[:50]],
                "next": rows[49][0] if len(rows) > 50 else None,
            }
    except (sqlite3.Error, ValueError) as error:
        raise HTTPException(503, "Imported agenda unavailable") from error
