from contextlib import asynccontextmanager
import logging
import sqlite3
from pathlib import Path
import os

from fastapi import FastAPI, HTTPException

logger = logging.getLogger("nexus")
VERSION = "0.1.0"

@asynccontextmanager
async def lifespan(app: FastAPI):
    root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nexus"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    app.state.db = root / "nexus.db"
    with sqlite3.connect(app.state.db) as db:
        db.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)")
        db.execute("INSERT OR IGNORE INTO schema_version VALUES (1)")
    logger.info("NEXUS Foundation initialized")
    yield
    logger.info("NEXUS Foundation stopped")

app = FastAPI(title="NEXUS", version=VERSION, lifespan=lifespan)

@app.get("/health")
def health():
    try:
        with sqlite3.connect(app.state.db) as db:
            db.execute("SELECT 1").fetchone()
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok", "version": VERSION, "database": "ok"}
