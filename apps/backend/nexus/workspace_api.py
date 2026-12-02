"""Exchange Workspace notes with the managed Markdown vault."""

import hashlib
import os
import stat
from contextlib import closing
from datetime import datetime, timezone
from typing import Annotated
from secrets import token_hex
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from nexus.memory_vault import directory
from nexus.workspace_collections import connection, guard, check_epoch, snapshot, validate_items, MAX_REVISION

router = APIRouter(prefix="/api/v1/workspace")


class NoteExport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    title: str = Field(min_length=1, max_length=100)
    markdown: str = Field(max_length=8000)
    confirmed: StrictBool


def note_file(body: NoteExport):
    if not body.confirmed:
        raise HTTPException(403, "Explicit vault access required")
    title = body.title.strip()
    if not title or any(ord(char) < 32 for char in title) or "\x00" in body.markdown:
        raise HTTPException(422, "Invalid note")
    try:
        raw = f"# {title}\n\n{body.markdown}".encode("utf-8")
    except UnicodeError as error:
        raise HTTPException(422, "Invalid note encoding") from error
    if len(raw) > 32_404:
        raise HTTPException(422, "Oversized note")
    name = f"workspace-{body.id}-{hashlib.sha256(raw).hexdigest()}.md"
    return name, raw


MAX_NOTE_BYTES = 32_404
MAX_EXPORTS = 1000
MAX_CHECKPOINTS = 2000
HISTORY_PAGE = 20
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sync_baseline(db, note_id, base, original):
    row = db.execute("SELECT checkpoint_digest FROM workspace_vault_sync WHERE note_id=? AND base_digest=?", (note_id, base)).fetchone()
    if row is None:
        return decode_note(note_id, original)[1]
    checkpoint = db.execute("SELECT content FROM workspace_vault_checkpoints WHERE note_id=? AND base_digest=? AND digest=?", (note_id, base, row[0])).fetchone()
    if checkpoint is None or digest(checkpoint[0]) != row[0]:
        raise HTTPException(503, "Invalid Workspace synchronization baseline")
    _, normalized = decode_note(note_id, checkpoint[0])
    return normalized


def now():
    return datetime.now(timezone.utc).isoformat()


def filename(note_id, base):
    return f"workspace-{note_id}-{base}.md"


def read_file(fd, name):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    descriptor = os.open(name, flags, dir_fd=fd)
    try:
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                or before.st_nlink != 1 or before.st_mode & 0o022):
            raise ValueError("Unsafe note")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            raw = handle.read(MAX_NOTE_BYTES + 1)
        after = os.fstat(descriptor)
        if (len(raw) > MAX_NOTE_BYTES or before.st_size != len(raw)
                or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError("Oversized or changing note")
        return raw
    finally:
        os.close(descriptor)


def decode_note(note_id, raw):
    heading, separator, markdown = raw.decode("utf-8").replace("\r\n", "\n").partition("\n\n")
    if not heading.startswith("# ") or not separator:
        raise ValueError("Invalid Markdown heading")
    edited = NoteExport(id=note_id, title=heading[2:], markdown=markdown, confirmed=True)
    _, normalized = note_file(edited)
    return {"title": edited.title.strip(), "markdown": edited.markdown}, normalized


def publish(fd, name, raw, guardian, epoch):
    temporary = f".workspace-{token_hex(16)}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with os.fdopen(os.open(temporary, flags, 0o600, dir_fd=fd), "wb") as handle:
        try:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
            check_epoch(guardian, epoch)
            os.link(temporary, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=fd)
    os.fsync(fd)


def register(db, note_id, raw):
    base = digest(raw)
    if not db.execute("SELECT 1 FROM workspace_vault_exports WHERE note_id=? AND base_digest=?",
                      (note_id, base)).fetchone():
        if db.execute("SELECT count(*) FROM workspace_vault_exports").fetchone()[0] >= MAX_EXPORTS:
            raise HTTPException(409, "Workspace export capacity reached")
        db.execute("INSERT INTO workspace_vault_exports VALUES (?,?,?,?)",
                   (note_id, base, raw, now()))
    return base


def original_for(db, note_id, base):
    row = db.execute("SELECT original FROM workspace_vault_exports WHERE note_id=? AND base_digest=?",
                     (note_id, base)).fetchone()
    if not row:
        raise HTTPException(404, "Unknown tracked export")
    if digest(row[0]) != base:
        raise HTTPException(503, "Invalid stored export")
    return row[0]


@router.post("/vault/export")
def export_note(request: Request, body: NoteExport):
    name, raw = note_file(body)
    store = request.app.state.advanced_memory
    guardian = request.app.state.core.guardian
    try:
        with guardian.lock:
            guard(guardian, "workspace.export")
            epoch = guardian.epoch
            with directory(store, create=True) as fd:
                # Keep an immutable base even if publication is interrupted.
                # Never replace an existing file, including an edited one.
                with closing(connection(request)) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    register(db, str(body.id), raw)
                    check_epoch(guardian, epoch)
                publish(fd, name, raw, guardian, epoch)
    except FileExistsError as error:
        raise HTTPException(409, "An export with this name already exists") from error
    except (OSError, ValueError) as error:
        raise HTTPException(503, "Vault unavailable") from error
    return {"filename": name, "directory": str(store.path.parent / "Vault" / "NEXUS-managed")}


@router.post("/vault/preview")
def preview_note(request: Request, body: NoteExport):
    name, original = note_file(body)
    guardian = request.app.state.core.guardian
    try:
        with guardian.lock:
            guard(guardian, "workspace.preview")
            epoch = guardian.epoch
            with directory(request.app.state.advanced_memory) as fd:
                raw = read_file(fd, name)
            edited, normalized = decode_note(body.id, raw)
            check_epoch(guardian, epoch)
        return {**edited, "changed": normalized != decode_note(body.id, original)[1]}
    except FileNotFoundError as error:
        raise HTTPException(404, "Export of this saved version not found") from error
    except (OSError, ValueError) as error:
        raise HTTPException(422, "Vault note unavailable or invalid") from error


class VaultSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    base_digest: Digest
    confirmed: StrictBool


class CheckpointRequest(VaultSelection):
    expected_digest: Digest


class RestoreRequest(VaultSelection):
    checkpoint_digest: Digest


def require_confirmation(body):
    if not body.confirmed:
        raise HTTPException(403, "Explicit vault access required")


class HistoryRequest(NoteExport):
    cursor: Digest | None = None


@router.post("/vault/history")
def export_history(request: Request, body: HistoryRequest):
    _, current = note_file(body)
    current = decode_note(body.id, current)[1]
    guardian = request.app.state.core.guardian
    note_id = str(body.id)
    result = []
    with guardian.lock:
        guard(guardian, "workspace.preview")
        epoch = guardian.epoch
        with closing(connection(request)) as db:
            if body.cursor is None:
                rows = db.execute(
                    "SELECT base_digest,original,created_at FROM workspace_vault_exports WHERE note_id=? ORDER BY created_at DESC,base_digest LIMIT ?",
                    (note_id, HISTORY_PAGE + 1)).fetchall()
            else:
                cursor = db.execute("SELECT created_at FROM workspace_vault_exports WHERE note_id=? AND base_digest=?",
                                    (note_id, body.cursor)).fetchone()
                if cursor is None:
                    raise HTTPException(404, "Unknown history cursor")
                rows = db.execute(
                    """SELECT base_digest,original,created_at FROM workspace_vault_exports
                    WHERE note_id=? AND (created_at < ? OR (created_at=? AND base_digest>?))
                    ORDER BY created_at DESC,base_digest LIMIT ?""",
                    (note_id, cursor[0], cursor[0], body.cursor, HISTORY_PAGE + 1)).fetchall()
            for base, original, created_at in rows[:HISTORY_PAGE]:
                if digest(original) != base:
                    raise HTTPException(503, "Invalid stored export")
                baseline = sync_baseline(db, note_id, base, original)
                base_note, _ = decode_note(body.id, baseline)
                item = {"base_digest": base, "base": base_note, "created_at": created_at,
                        "filename": filename(note_id, base), "status": "missing",
                        "checkpoints": [dict(digest=d, created_at=t) for d, t in db.execute(
                            "SELECT digest,created_at FROM workspace_vault_checkpoints WHERE note_id=? AND base_digest=? ORDER BY created_at DESC,digest",
                            (note_id, base))]}
                try:
                    with directory(request.app.state.advanced_memory) as fd:
                        raw = read_file(fd, item["filename"])
                    external, normalized = decode_note(body.id, raw)
                    item.update(external=external, external_digest=digest(raw))
                    item["status"] = (
                        "unchanged" if normalized == current
                        else "local_changed" if normalized == baseline
                        else "external_changed" if current == baseline
                        else "conflict"
                    )
                except FileNotFoundError:
                    pass
                except (OSError, ValueError, HTTPException):
                    item["status"] = "invalid"
                result.append(item)
        check_epoch(guardian, epoch)
    return {"exports": result, "next_cursor": rows[HISTORY_PAGE - 1][0] if len(rows) > HISTORY_PAGE else None}


@router.post("/vault/checkpoint")
def checkpoint(request: Request, body: CheckpointRequest):
    require_confirmation(body)
    guardian = request.app.state.core.guardian
    note_id, base = str(body.id), body.base_digest
    with guardian.lock:
        guard(guardian, "workspace.preview")
        guard(guardian, "workspace.write")
        epoch = guardian.epoch
        with closing(connection(request)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            original_for(db, note_id, base)
            try:
                with directory(request.app.state.advanced_memory) as fd:
                    raw = read_file(fd, filename(note_id, base))
                decode_note(body.id, raw)
            except (OSError, ValueError) as error:
                raise HTTPException(422, "Vault note unavailable or invalid") from error
            if digest(raw) != body.expected_digest:
                raise HTTPException(409, "Vault changed since preview")
            store_checkpoint(db, note_id, base, raw)
            check_epoch(guardian, epoch)
    return {"digest": body.expected_digest}


@router.post("/vault/restore")
def restore(request: Request, body: RestoreRequest):
    require_confirmation(body)
    guardian = request.app.state.core.guardian
    note_id, base = str(body.id), body.base_digest
    name = filename(note_id, base)
    store = request.app.state.advanced_memory
    try:
        with guardian.lock:
            guard(guardian, "workspace.export")
            epoch = guardian.epoch
            with closing(connection(request)) as db:
                original = original_for(db, note_id, base)
                if body.checkpoint_digest == base:
                    raw = original
                else:
                    row = db.execute(
                        "SELECT content FROM workspace_vault_checkpoints WHERE note_id=? AND base_digest=? AND digest=?",
                        (note_id, base, body.checkpoint_digest)).fetchone()
                    if not row:
                        raise HTTPException(404, "Unknown checkpoint")
                    raw = row[0]
                if digest(raw) != body.checkpoint_digest:
                    raise HTTPException(503, "Invalid stored checkpoint")
                decode_note(body.id, raw)
            with directory(store, create=True) as fd:
                publish(fd, name, raw, guardian, epoch)
    except FileExistsError as error:
        raise HTTPException(409, "Existing vault file was preserved") from error
    except (OSError, ValueError) as error:
        raise HTTPException(503, "Vault recovery unavailable") from error
    return {"filename": name, "digest": body.checkpoint_digest}


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool
    cursor: Annotated[str, Field(pattern=r"^(?:[0-9a-f-]{36}:[0-9a-f]{64})?$")] = ""


SCAN_PAGE = 50


@router.post("/vault/scan")
def scan_exports(request: Request, body: ScanRequest):
    """Read-only, bounded monitoring of registered exports against saved notes."""
    require_confirmation(body)
    guardian = request.app.state.core.guardian
    after_id, _, after_base = body.cursor.partition(":")
    result = []
    with guardian.lock:
        guard(guardian, "workspace.preview")
        guard(guardian, "workspace.read")
        epoch = guardian.epoch
        with closing(connection(request)) as db:
            saved = {note["id"]: note for note in snapshot(db, "notes")["items"]}
            rows = db.execute(
                """SELECT note_id,base_digest,original FROM workspace_vault_exports
                WHERE (note_id,base_digest) > (?,?)
                ORDER BY note_id,base_digest LIMIT ?""",
                (after_id, after_base, SCAN_PAGE + 1),
            ).fetchall()
            for note_id, base, original in rows[:SCAN_PAGE]:
                check_epoch(guardian, epoch)
                if str(UUID(note_id)) != note_id or digest(original) != base:
                    raise HTTPException(503, "Invalid tracked export")
                local = saved.get(note_id)
                item = {"id": note_id, "base_digest": base, "filename": filename(note_id, base),
                        "title": local["title"] if local else "(nota não encontrada)",
                        "archived": bool(local and local.get("archived")),
                        "status": "orphan" if local is None else "missing"}
                if local is not None:
                    baseline = sync_baseline(db, note_id, base, original)
                    try:
                        _, current = note_file(NoteExport(id=note_id, title=local["title"],
                                                         markdown=local["markdown"], confirmed=True))
                        current = decode_note(note_id, current)[1]
                        with directory(request.app.state.advanced_memory) as fd:
                            external = read_file(fd, item["filename"])
                        _, normalized = decode_note(note_id, external)
                        item["status"] = (
                            "unchanged" if normalized == current
                            else "local_changed" if normalized == baseline
                            else "external_changed" if current == baseline
                            else "conflict"
                        )
                    except FileNotFoundError:
                        pass
                    except (OSError, ValueError, HTTPException):
                        item["status"] = "invalid"
                result.append(item)
        check_epoch(guardian, epoch)
    next_cursor = ":".join(rows[SCAN_PAGE - 1][:2]) if len(rows) > SCAN_PAGE else None
    return {"entries": result, "next_cursor": next_cursor}


def store_checkpoint(db, note_id, base, raw):
    key = digest(raw)
    if not db.execute(
        "SELECT 1 FROM workspace_vault_checkpoints WHERE note_id=? AND base_digest=? AND digest=?",
        (note_id, base, key)).fetchone():
        if db.execute("SELECT count(*) FROM workspace_vault_checkpoints").fetchone()[0] >= MAX_CHECKPOINTS:
            raise HTTPException(409, "Workspace checkpoint capacity reached")
        db.execute("INSERT INTO workspace_vault_checkpoints VALUES (?,?,?,?,?)",
                   (note_id, base, key, raw, now()))
    return key


class ApplyRequest(CheckpointRequest):
    expected_revision: Annotated[int, Field(strict=True, ge=1, lt=MAX_REVISION)]


@router.post("/vault/apply")
def apply_external(request: Request, body: ApplyRequest):
    """Apply a reviewed, conflict-free external version and its backup atomically."""
    require_confirmation(body)
    guardian = request.app.state.core.guardian
    note_id, base = str(body.id), body.base_digest
    with guardian.lock:
        guard(guardian, "workspace.preview")
        guard(guardian, "workspace.read")
        guard(guardian, "workspace.write")
        epoch = guardian.epoch
        with closing(connection(request)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            original = original_for(db, note_id, base)
            baseline = sync_baseline(db, note_id, base, original)
            current = snapshot(db, "notes")
            if current["revision"] != body.expected_revision:
                raise HTTPException(409, "Workspace revision conflict")
            note = next((item for item in current["items"] if item["id"] == note_id), None)
            if note is None:
                raise HTTPException(404, "Workspace note not found")
            if note.get("archived"):
                raise HTTPException(409, "Restore archived note before synchronization")
            _, local = note_file(NoteExport(id=body.id, title=note["title"],
                                             markdown=note["markdown"], confirmed=True))
            local = decode_note(body.id, local)[1]
            try:
                with directory(request.app.state.advanced_memory) as fd:
                    raw = read_file(fd, filename(note_id, base))
                external, normalized = decode_note(body.id, raw)
            except (OSError, ValueError) as error:
                raise HTTPException(422, "Vault note unavailable or invalid") from error
            if digest(raw) != body.expected_digest:
                raise HTTPException(409, "Vault changed since preview")
            if local != baseline or normalized == local:
                raise HTTPException(409, "No conflict-free external change")
            # Match desktop UTF-16 input limits before committing an external note.
            if len(external["title"].encode("utf-16-le")) > 200 or len(external["markdown"].encode("utf-16-le")) > 16000:
                raise HTTPException(422, "External note exceeds desktop limits")
            check_epoch(guardian, epoch)
            # Keep exact external bytes as well as the prior local revision.
            key = store_checkpoint(db, note_id, base, raw)
            prior = {k: note[k] for k in ("title", "markdown", "projectId", "taskKey", "decisionId", "memoryId", "tags") if k in note}
            prior["savedAt"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            updated = {**note, **external, "revisions": [prior, *note.get("revisions", [])][:3]}
            items = [updated if item["id"] == note_id else item for item in current["items"]]
            try:
                serialized = validate_items("notes", items)
            except (ValueError, TypeError, OverflowError) as error:
                raise HTTPException(422, "Invalid synchronized note") from error
            revision = current["revision"] + 1
            db.execute("UPDATE workspace_collections SET revision=?,items=?,updated_at=? WHERE name='notes'",
                       (revision, serialized, now()))
            db.execute(
                """INSERT INTO workspace_vault_sync VALUES (?,?,?)
                ON CONFLICT(note_id,base_digest) DO UPDATE SET checkpoint_digest=excluded.checkpoint_digest""",
                (note_id, base, key))
            check_epoch(guardian, epoch)
        return {"revision": revision, "items": items}
