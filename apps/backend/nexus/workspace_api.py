"""Export Workspace notes to the managed Markdown vault."""

import hashlib
import os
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


@router.post("/vault/export")
def export_note(request: Request, body: NoteExport):
    if not body.confirmed:
        raise HTTPException(403, "Explicit export required")
    title = body.title.strip()
    if not title or any(ord(char) < 32 for char in title) or "\x00" in body.markdown:
        raise HTTPException(422, "Invalid note")
    raw = f"# {title}\n\n{body.markdown}".encode()
    name = f"workspace-{body.id}-{hashlib.sha256(raw).hexdigest()}.md"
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
