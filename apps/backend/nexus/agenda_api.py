"""Authenticated access to reminders and history staged from the legacy Agenda."""

from contextlib import closing
import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request

from nexus.intelligence import authorize
from nexus.agenda_import import check_archive, MAX_PAYLOAD_BYTES

router = APIRouter(prefix="/api/v1/agenda")


@router.get("/imported/{kind}")
def list_imported(
    request: Request,
    kind: Literal["scheduled_jobs", "notifications"],
    after: str = Query(default="", max_length=200),
):
    guardian = request.app.state.core.guardian
    uri = request.app.state.db.absolute().as_uri() + "?mode=ro"
    try:
        with guardian.lock:
            authorize(request, "agenda.read")
            epoch = guardian.epoch
            with closing(sqlite3.connect(uri, uri=True)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("BEGIN")
                rows = []
                if check_archive(db):
                    rows = db.execute(
                        """SELECT legacy_id, payload FROM agenda_legacy_import
                        WHERE kind=? AND legacy_id>? ORDER BY legacy_id LIMIT 51""",
                        (kind, after),
                    ).fetchall()
                items = []
                for ident, payload in rows[:50]:
                    if not isinstance(payload, str) or len(payload.encode("utf-8")) > MAX_PAYLOAD_BYTES:
                        raise ValueError("Invalid archived payload")
                    item = json.loads(payload)
                    if not isinstance(item, dict) or item.get("id") != ident:
                        raise ValueError("Invalid archived identity")
                    items.append(item)
            # Guardian.require writes an audit row, including in unmanaged mode
            # where Guardian and the archive use the same SQLite database.
            # Release the read transaction before that write.
            authorize(request, "agenda.read")
            if guardian.epoch != epoch:
                raise HTTPException(403, "Forbidden")
            return {
                "items": items,
                "next": rows[49][0] if len(rows) > 50 else None,
            }
    except (sqlite3.Error, ValueError) as error:
        raise HTTPException(503, "Imported agenda unavailable") from error
