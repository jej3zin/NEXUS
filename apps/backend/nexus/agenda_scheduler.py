"""Explicit session reminders, claimed once per event, civil day and zone."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
from secrets import token_hex

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from nexus.agenda_events import AgendaContract, AgendaEvent
from nexus.workspace_collections import check_epoch, connection, guard, snapshot

router = APIRouter(prefix="/api/v1/agenda/reminders")
INSTANCE = token_hex(16)


class Start(AgendaContract):
    confirmed: bool


class Session(AgendaContract):
    instance: str = Field(pattern=r"^[0-9a-f]{32}$")
    epoch: int = Field(ge=0)


@router.post("/start")
def start(body: Start, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        guard(guardian, "agenda.notify")
        if not body.confirmed:
            raise HTTPException(403, "Explicit scheduling confirmation required")
        return {"instance": INSTANCE, "epoch": guardian.epoch}


def claim_due(db, now):
    # Only the event count leaves the scheduler. Keep reminder titles local
    # to the Agenda editor, including when native notifications are enabled.
    items = snapshot(db, "agenda")["items"]
    db.execute("DELETE FROM agenda_deliveries WHERE claimed_at < ?", ((now - timedelta(days=60)).isoformat(),))
    completed = {item["id"] for item in items if item.get("state") == "completed"}
    count = 0
    for raw in items:
        event = AgendaEvent.model_validate(raw)
        day = event.due(now, completed)
        if day is not None:
            inserted = db.execute(
                "INSERT OR IGNORE INTO agenda_deliveries(event,day,zone,claimed_at) VALUES(?,?,?,?)",
                (event.id, day, event.timezone, now.isoformat()),
            )
            count += inserted.rowcount
    return count


@router.post("/claim")
def claim(body: Session, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        guard(guardian, "agenda.notify")
        if body.instance != INSTANCE:
            raise HTTPException(403, "Reminder session expired")
        check_epoch(guardian, body.epoch)
        with closing(connection(request)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            count = claim_due(db, datetime.now(timezone.utc))
            check_epoch(guardian, body.epoch)
    return {"due": count}
