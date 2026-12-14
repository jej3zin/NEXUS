"""Local all-day reminders with explicit session consent and durable occurrence history."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import logging
from secrets import token_hex
import sqlite3
from threading import Event, Thread
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from nexus.guardian import Decision
from nexus.agenda_events import AgendaContract, AgendaEvent
from nexus.workspace_collections import check_epoch, connection, guard, snapshot

router = APIRouter(prefix="/api/v1/agenda/reminders")
logger = logging.getLogger(__name__)


class Start(AgendaContract):
    confirmed: bool
    background: bool = False
    recovery: Literal["today", "past_week"] = "today"


class Session(AgendaContract):
    instance: str = Field(pattern=r"^[0-9a-f]{32}$")
    epoch: int = Field(ge=0)


class Empty(AgendaContract):
    pass


def eligible_tasks(db, project_id):
    project = db.execute("SELECT state FROM strategic_projects WHERE id=?", (project_id,)).fetchone()
    if not project or project[0] != "active":
        return set()
    tasks = db.execute("SELECT key,state,definition FROM strategic_tasks WHERE project_id=?", (project_id,)).fetchall()
    completed = {key for key, state, _ in tasks if state == "completed"}
    return {key for key, state, definition in tasks if state in ("pending", "running", "awaiting_review")
            and completed.issuperset(json.loads(definition)["depends_on"])}


def claim_due(db, now, lookback=0, *, allow_projects=True):
    items = snapshot(db, "agenda")["items"]
    completed = {
        item["id"] for item in items
        if item.get("state") == "completed"
    }
    db.execute("DELETE FROM agenda_deliveries WHERE claimed_at < ?", ((now - timedelta(days=60)).isoformat(),))
    count = 0
    projects = {}
    for raw in items:
        event = AgendaEvent.model_validate(raw)
        if not event.reminder or not event.notify:
            continue
        if event.taskKey:
            if not allow_projects:
                continue
            if event.projectId not in projects:
                projects[event.projectId] = eligible_tasks(db, event.projectId)
            if event.taskKey not in projects[event.projectId]:
                continue
        today = now.astimezone(ZoneInfo(event.timezone)).date()
        for offset in range(lookback, -1, -1):
            day = event.due_on(today - timedelta(days=offset), completed)
            if day is not None:
                inserted = db.execute(
                    "INSERT OR IGNORE INTO agenda_deliveries(event,day,zone,claimed_at) VALUES(?,?,?,?)",
                    (event.id, day, event.timezone, now.isoformat()),
                )
                count += inserted.rowcount
    return count


class ReminderScheduler:
    def __init__(self, path, guardian):
        self.path = path
        self.guardian = guardian
        self.session = None
        self.background = False
        self.lookback = 0
        self.pending = 0
        self.closed = Event()
        self.thread = Thread(target=self.run, name="agenda-reminders", daemon=True)

    def pause(self):
        self.session = None
        self.background = False
        self.pending = 0

    def collect(self, *, drain=False):
        # Collection is serialized by the caller. Only the final transaction
        # commit and delivery publication hold the independent stop lease.
        epoch = self.session.epoch
        allow_projects = self.guardian.policy.evaluate("projects.read") == Decision.ALLOW
        actions = ("agenda.notify", "projects.read") if allow_projects else ("agenda.notify",)
        try:
            with closing(sqlite3.connect(self.path.absolute().as_uri()+"?mode=rw", uri=True, timeout=1)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                count = claim_due(db, datetime.now(timezone.utc), self.lookback,
                                  allow_projects=allow_projects)
                with self.guardian.authorized_publication(epoch, actions):
                    db.commit()
                    self.pending += count
                    if drain:
                        result = self.pending
                        self.pending = 0
                        return result
        except PermissionError as error:
            raise HTTPException(403, "Reminder publication revoked") from error
        except (OSError, sqlite3.Error, ValueError) as error:
            raise HTTPException(503, "Reminder collection unavailable") from error

    def tick(self):
        with self.guardian.lock:
            if not self.background or not self.session:
                return
            try:
                guard(self.guardian, "agenda.notify")
                check_epoch(self.guardian, self.session.epoch)
                self.collect()
            except (HTTPException, sqlite3.Error, ValueError):
                self.pause()
                logger.warning("Agenda background reminders paused")

    def run(self):
        while not self.closed.wait(60):
            self.tick()


@router.post("/start")
def start(body: Start, request: Request):
    scheduler = request.app.state.agenda_scheduler
    guardian = scheduler.guardian
    with guardian.lock:
        guard(guardian, "agenda.notify")
        if not body.confirmed:
            raise HTTPException(403, "Explicit scheduling confirmation required")
        if scheduler.session is None or scheduler.session.epoch != guardian.epoch:
            scheduler.pause()
            scheduler.session = Session(instance=token_hex(16), epoch=guardian.epoch)
        scheduler.background = body.background
        scheduler.lookback = 7 if body.recovery == "past_week" else 0
        return scheduler.session


def check_session(scheduler, body):
    if body != scheduler.session:
        raise HTTPException(403, "Reminder session expired")
    check_epoch(scheduler.guardian, body.epoch)


@router.post("/claim")
def claim(body: Session, request: Request):
    scheduler = request.app.state.agenda_scheduler
    with scheduler.guardian.lock:
        guard(scheduler.guardian, "agenda.notify")
        check_session(scheduler, body)
        try:
            return {"due": scheduler.collect(drain=True)}
        except HTTPException:
            scheduler.pause()
            raise


@router.post("/pause")
def pause(body: Session, request: Request):
    scheduler = request.app.state.agenda_scheduler
    with scheduler.guardian.lock:
        guard(scheduler.guardian, "agenda.notify")
        check_session(scheduler, body)
        scheduler.pause()
        return {"paused": True}


@router.post("/status")
def status(body: Empty, request: Request):
    scheduler = request.app.state.agenda_scheduler
    with scheduler.guardian.lock:
        guard(scheduler.guardian, "agenda.notify")
        if scheduler.session and scheduler.session.epoch != scheduler.guardian.epoch:
            scheduler.pause()
        return {"session": scheduler.session if scheduler.background else None,
                "recovery": "past_week" if scheduler.lookback else "today"}


@router.post("/history")
def history(body: Empty, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock, closing(connection(request)) as db:
        guard(guardian, "agenda.read")
        epoch = guardian.epoch
        cutoff = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
        rows = db.execute(
            "SELECT event,day,zone,claimed_at FROM agenda_deliveries WHERE claimed_at >= ? "
            "ORDER BY claimed_at DESC,day DESC,event LIMIT 50", (cutoff,),
        ).fetchall()
        check_epoch(guardian, epoch)
        return [{"event": e, "day": d, "zone": z, "claimed_at": t} for e,d,z,t in rows]
