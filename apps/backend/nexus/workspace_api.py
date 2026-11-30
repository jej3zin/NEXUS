"""Exchange Workspace notes with the managed Markdown vault."""

import hashlib
import os
import stat
from secrets import token_hex
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from nexus.memory_vault import directory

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
    raw = f"# {title}\n\n{body.markdown}".encode()
    name = f"workspace-{body.id}-{hashlib.sha256(raw).hexdigest()}.md"
    return name, raw


@router.post("/vault/export")
def export_note(request: Request, body: NoteExport):
    name, raw = note_file(body)
    store = request.app.state.advanced_memory
    guardian = request.app.state.core.guardian

    try:
        with guardian.lock:
            guardian.require("workspace.export")
            epoch = guardian.epoch
            with directory(store, create=True) as fd:
                temporary = f".workspace-{token_hex(16)}.tmp"
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                with os.fdopen(os.open(temporary, flags, 0o600, dir_fd=fd), "wb") as handle:
                    try:
                        handle.write(raw)
                        handle.flush()
                        os.fsync(handle.fileno())
                        if guardian.epoch != epoch or guardian.status()["stopped"]:
                            raise PermissionError("Export revoked")
                        os.link(temporary, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
                    finally:
                        os.unlink(temporary, dir_fd=fd)
                os.fsync(fd)
    except PermissionError as error:
        raise HTTPException(403, "Workspace export denied") from error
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
            guardian.require("workspace.preview")
            with directory(request.app.state.advanced_memory) as fd:
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as handle:
                    before = os.fstat(handle.fileno())
                    if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                            or before.st_nlink != 1 or before.st_mode & 0o022):
                        raise ValueError("Unsafe note")
                    raw = handle.read(32_405)
                    after = os.fstat(handle.fileno())
                    if (len(raw) > 32_404 or before.st_size != len(raw)
                            or (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns)):
                        raise ValueError("Oversized or changing note")
        if raw == original:
            return {"title": body.title.strip(), "markdown": body.markdown, "changed": False}
        heading, separator, markdown = raw.decode("utf-8").replace("\r\n", "\n").partition("\n\n")
        if not heading.startswith("# ") or not separator:
            raise ValueError("Invalid Markdown heading")
        edited = body.model_copy(update={"title": heading[2:], "markdown": markdown})
        edited = NoteExport.model_validate(edited.model_dump())
        _, normalized = note_file(edited)
    except PermissionError as error:
        raise HTTPException(403, "Workspace vault access denied") from error
    except FileNotFoundError as error:
        raise HTTPException(404, "Export of this saved version not found") from error
    except (OSError, ValueError) as error:
        raise HTTPException(422, "Vault note unavailable or invalid") from error
    return {"title": edited.title.strip(), "markdown": edited.markdown, "changed": normalized != original}
