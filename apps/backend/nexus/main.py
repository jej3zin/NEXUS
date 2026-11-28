from contextlib import asynccontextmanager, closing
import logging
import sqlite3
from pathlib import Path
import os

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from nexus.core import Core

logger = logging.getLogger("nexus")
VERSION = "0.1.0"

@asynccontextmanager
async def lifespan(app: FastAPI):
    root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nexus" / "foundation"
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

app = FastAPI(title="NEXUS Foundation", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

@app.middleware("http")
async def local_boundary(request: Request, call_next):
    if request.headers.get("origin") is not None:
        logger.warning("Rejected browser-origin request")
        return JSONResponse(status_code=403, content={"detail": "Local native clients only"})
    response = await call_next(request)
    logger.info("Foundation request method=%s status=%s", request.method, response.status_code)
    return response

@app.get("/health")
def health():
    try:
        app.state.core.guardian.require("health.read")
    except PermissionError:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        with closing(sqlite3.connect(app.state.db.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("SELECT version FROM schema_version").fetchall() != [(1,)]:
                raise sqlite3.DatabaseError("Unexpected schema")
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok", "version": VERSION, "database": "ok"}
