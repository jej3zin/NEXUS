"""Durable, revision-checked local Workspace collections."""

from contextlib import closing
from datetime import datetime, timezone
import json
import math
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator
from starlette.concurrency import run_in_threadpool

from nexus.agenda_events import AgendaEvent, validate_dependencies

router = APIRouter(prefix="/api/v1/workspace/collections")
Collection = Literal["notes", "decisions", "tables", "agenda"]
MAX_BYTES = 24 * 1024 * 1024
MAX_REVISION = 2**53 - 1
def utf16_limit(limit):
    def validate(value):
        if len(value.encode("utf-16-le")) > limit * 2:
            raise ValueError("Text exceeds desktop limit")
        return value
    return AfterValidator(validate)


Identity = Annotated[str, Field(min_length=1, max_length=64), utf16_limit(64)]
Link = Annotated[str, Field(max_length=64), utf16_limit(64)]
Title = Annotated[str, Field(min_length=1, max_length=100), utf16_limit(100)]
Text = Annotated[str, Field(max_length=8000), utf16_limit(8000)]
Name = Annotated[str, Field(min_length=1, max_length=60), utf16_limit(60)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NoteContent(Contract):
    title: Title
    markdown: Text
    projectId: Link = ""
    taskKey: Link = ""
    decisionId: Link = ""
    memoryId: Link = ""
    tags: Annotated[str, Field(max_length=240), utf16_limit(240)] = ""

    @model_validator(mode="after")
    def check_content(self):
        if not self.title.strip() or (self.taskKey and not self.projectId):
            raise ValueError("Invalid note content")
        return self


class Revision(NoteContent):
    savedAt: Annotated[str, Field(min_length=1, max_length=24)]

    @model_validator(mode="after")
    def check_date(self):
        datetime.fromisoformat(self.savedAt.replace("Z", "+00:00"))
        return self


class Note(NoteContent):
    id: Identity
    revisions: Annotated[list[Revision], Field(max_length=3)] = Field(default_factory=list)
    archived: bool = False


class Decision(Contract):
    id: Identity
    title: Title
    rationale: Annotated[str, Field(max_length=2000), utf16_limit(2000)]

    @model_validator(mode="after")
    def check_title(self):
        if not self.title.strip():
            raise ValueError("Empty decision title")
        return self


class Column(Contract):
    name: Name
    type: Literal["text", "number", "boolean"]


class Row(Contract):
    id: Identity
    cells: Annotated[list[str | int | float | bool | None], Field(max_length=6)]


class Table(Contract):
    id: Identity
    name: Name
    columns: Annotated[list[Column], Field(min_length=1, max_length=6)]
    rows: Annotated[list[Row], Field(max_length=30)]

    @model_validator(mode="after")
    def check_table(self):
        names = [column.name.strip().lower() for column in self.columns]
        if not self.name.strip() or not all(names) or len(set(names)) != len(names):
            raise ValueError("Invalid table names")
        if len({row.id for row in self.rows}) != len(self.rows):
            raise ValueError("Duplicate row")
        for row in self.rows:
            if len(row.cells) != len(self.columns):
                raise ValueError("Invalid row length")
            for cell, column in zip(row.cells, self.columns):
                if cell is None:
                    continue
                if column.type == "text":
                    valid = type(cell) is str and len(cell.encode("utf-16-le")) <= 320
                elif column.type == "boolean":
                    valid = type(cell) is bool
                else:
                    valid = type(cell) in (int, float)
                    if valid:
                        try:
                            number = float(cell)
                            valid = math.isfinite(number) and (type(cell) is float or int(number) == cell)
                        except OverflowError:
                            valid = False
                if not valid:
                    raise ValueError("Invalid typed cell")
        return self


ADAPTERS = {
    "agenda": TypeAdapter(Annotated[list[AgendaEvent], Field(max_length=100)]),
    "notes": TypeAdapter(Annotated[list[Note], Field(max_length=100)]),
    "decisions": TypeAdapter(Annotated[list[Decision], Field(max_length=50)]),
    "tables": TypeAdapter(Annotated[list[Table], Field(max_length=10)]),
}


class SaveRequest(Contract):
    expected_revision: Annotated[int, Field(ge=0, lt=MAX_REVISION)]
    items: Annotated[list[dict], Field(max_length=100)]


def validate_items(name, items):
    validated = ADAPTERS[name].validate_python(items, strict=True)
    if len({item.id for item in validated}) != len(validated):
        raise ValueError("Duplicate collection identity")
    if name == "agenda":
        validate_dependencies(validated)
    if name == "notes":
        archived = sum(item.archived for item in validated)
        if archived > 50 or len(validated) - archived > 50:
            raise ValueError("Note capacity exceeded")
    # Preserve legacy optional fields and ordering, rather than rewriting the
    # browser's old notes. Reject non-JSON and malformed Unicode.
    raw = json.dumps(items, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Collection too large")
    return raw


def connection(request):
    return sqlite3.connect(request.app.state.db.absolute().as_uri() + "?mode=rw", uri=True)


def guard(guardian, action):
    try:
        guardian.require(action)
    except PermissionError as error:
        raise HTTPException(403, "Workspace access denied") from error


def check_epoch(guardian, epoch):
    if guardian.epoch != epoch or guardian.status()["stopped"]:
        raise HTTPException(403, "Workspace access revoked")


def storage_table(name):
    return "agenda_collection" if name == "agenda" else "workspace_collections"


def snapshot(db, name):
    row = db.execute(
        f"SELECT revision, items FROM {storage_table(name)} WHERE name=?", (name,)
    ).fetchone()
    if row is None:
        return {"revision": 0, "items": []}
    try:
        items = json.loads(row[1])
        validate_items(name, items)
    except (ValueError, TypeError, OverflowError) as error:
        raise HTTPException(503, "Stored Workspace collection is invalid") from error
    return {"revision": row[0], "items": items}


@router.get("/{name}")
def read_collection(name: Collection, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        guard(guardian, "agenda.read" if name == "agenda" else "workspace.read")
        epoch = guardian.epoch
        with closing(connection(request)) as db:
            result = snapshot(db, name)
        check_epoch(guardian, epoch)
        return result


def commit_collection(name, request, raw_body):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        guard(guardian, "agenda.write" if name == "agenda" else "workspace.write")
        epoch = guardian.epoch
        try:
            body = SaveRequest.model_validate_json(raw_body)
            raw = validate_items(name, body.items)
        except (ValidationError, ValueError, TypeError, OverflowError) as error:
            raise HTTPException(422, "Invalid Workspace collection") from error
        with closing(connection(request)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = snapshot(db, name)
            if current["revision"] != body.expected_revision:
                raise HTTPException(409, "Workspace revision conflict")
            check_epoch(guardian, epoch)
            revision = body.expected_revision + 1
            db.execute(
                f"""INSERT INTO {storage_table(name)}(name,revision,items,updated_at)
                VALUES (?,?,?,?) ON CONFLICT(name) DO UPDATE SET
                revision=excluded.revision,items=excluded.items,updated_at=excluded.updated_at""",
                (name, revision, raw, datetime.now(timezone.utc).isoformat()),
            )
            check_epoch(guardian, epoch)
        return {"revision": revision, "items": body.items}


@router.put("/{name}")
async def save_collection(name: Collection, request: Request):
    # Enforce a bounded request even for chunked uploads, before JSON parsing.
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Workspace request too large")
        body.extend(chunk)
    return await run_in_threadpool(commit_collection, name, request, bytes(body))
