from contextlib import asynccontextmanager, closing
import logging
import sqlite3
from pathlib import Path
import os

from fastapi import FastAPI, HTTPException
from nexus.core import Core

logger = logging.getLogger("nexus")
VERSION = "0.1.0"

@asynccontextmanager
async def lifespan(app: FastAPI):
    root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nexus"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    app.state.db = root / "nexus.db"
    with closing(sqlite3.connect(app.state.db)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)")
        db.execute("INSERT OR IGNORE INTO schema_version VALUES (1)")
    app.state.core = Core()
    app.state.core.events.publish("ready", {"version": VERSION})
    logger.info("NEXUS Foundation initialized")
    try:
        yield
    finally:
        logger.info("NEXUS Foundation stopped")

app = FastAPI(title="NEXUS", version=VERSION, lifespan=lifespan)

@app.get("/health")
def health():
    app.state.core.guardian.require("health.read")
    try:
        with closing(sqlite3.connect(app.state.db.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("SELECT version FROM schema_version").fetchall() != [(1,)]:
                raise sqlite3.DatabaseError("Unexpected schema")
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok", "version": VERSION, "database": "ok"}
