from asyncio import Event, TimeoutError, create_task, to_thread, wait_for
from contextlib import asynccontextmanager
import logging
import sqlite3
from pathlib import Path
import os
import secrets
import stat

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from nexus.core import Core
from nexus.model_router import ModelCatalog
from nexus.model_router_api import router as model_router
from nexus.advanced_memory import AdvancedMemory
from nexus.advanced_memory_api import router as advanced_memory_router
from nexus.metacognition import ReviewSessions
from nexus.metacognition_api import router as metacognition_router
from nexus.cognition_store import CognitionStore
from nexus.cognition_api import router as cognition_router
from nexus.projects import ProjectStore
from nexus.projects_api import router as projects_router
from nexus.skills import SkillStore
from nexus.skills_api import router as skills_router
from nexus.research import ResearchEngine, ResearchStore
from nexus.research_api import router as research_router
from nexus.schema import check_schema, initialize_schema
from nexus.integrations import Registry
from nexus.integrations_api import router as integrations_router
from nexus.resources_api import router as resources_router
from nexus.learning import LearningStore
from nexus.learning_api import router as learning_router
from nexus.agents import AgentTasks
from nexus.agent_scheduler import supervise_scheduled_tasks
from nexus.agents_api import router as agents_router
from nexus.guardian import RuntimeGuardian, Policy
from nexus.guardian_api import router as guardian_router
from nexus.evolution_api import router as evolution_router
from nexus.backups_api import router as backups_router, scheduled_backup
from nexus.spectral_seal_api import router as spectral_seal_router
from nexus.home_timeline import router as home_timeline_router
from nexus.local_update_api import router as local_update_router
from nexus.memory import MemoryStore
from nexus.memory_api import router as memory_router
from nexus.intelligence import router as intelligence_router

logger = logging.getLogger("nexus")
VERSION = "1.0.0"

async def supervise_backups(database, guardian, closing):
    while not closing.is_set():
        await to_thread(scheduled_backup, database, guardian)
        try:
            await wait_for(closing.wait(), timeout=60)
        except TimeoutError:
            continue


@asynccontextmanager
async def lifespan(app: FastAPI):
    root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nexus" / "foundation"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not root.is_absolute() or root.is_symlink() or root.stat().st_uid != os.getuid():
        raise RuntimeError("Unsafe Foundation data directory")
    root.chmod(0o700)
    token_path = root / "api-token"
    try:
        fd = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w") as handle:
            handle.write(secrets.token_hex(32))
    fd = os.open(token_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd) as handle:
        meta = os.fstat(handle.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
            raise RuntimeError("Unsafe Foundation token")
        app.state.token = handle.read(65).strip()
    if len(app.state.token) != 64 or any(c not in "0123456789abcdef" for c in app.state.token):
        raise RuntimeError("Invalid Foundation token")
    app.state.db = root / "nexus.db"
    initialize_schema(app.state.db)
    app.state.memory = MemoryStore(app.state.db)
    app.state.memory.initialize()
    app.state.advanced_memory = AdvancedMemory(app.state.db)
    app.state.model_catalog = ModelCatalog(app.state.db)
    app.state.learning = LearningStore(app.state.db)
    app.state.skills = SkillStore(app.state.db)
    app.state.projects = ProjectStore(app.state.db)
    app.state.cognition = CognitionStore(app.state.db)
    app.state.metacognition = ReviewSessions()
    app.state.research = ResearchEngine(ResearchStore(app.state.db))
    app.state.integrations = Registry(app.state.db)
    app.state.agents = AgentTasks(app.state.db)
    app.state.core = Core(guardian=RuntimeGuardian(app.state.db, Policy(
        allowed=frozenset({"health.read", "models.read", "models.configure", "chat.generate", "vision.analyze", "documents.read", "memory.read", "voice.capture", "voice.speak", "screen.capture", "folder.select", "camera.preview",
                           "memory.write", "memory.delete", "guardian.read", "seals.verify", "seals.manage", "seals.sign", "backups.read", "backups.create", "guardian.stop", "guardian.resume", "agents.read", "agents.write", "agents.run", "agents.cancel", "learning.read", "learning.write", "learning.review", "resources.read", "resources.configure", "linux.diagnostics.read", "integrations.read", "integrations.write", "integrations.invoke", "research.read", "research.capture", "research.delete", "skills.read", "skills.propose", "skills.evaluate", "skills.review", "skills.activate", "skills.run", "projects.read", "projects.propose", "projects.review", "projects.control", "projects.run", "cognition.analyze", "cognition.read", "cognition.write", "metacognition.review"}),
        approval_required=frozenset({"system.execute", "files.write", "network.external"})
    )))
    app.state.core.events.publish("ready", {"version": VERSION})
    scheduler_closing = Event()
    scheduler = create_task(supervise_scheduled_tasks(app.state.agents, app.state.core.guardian, scheduler_closing))
    backup_scheduler = create_task(supervise_backups(app.state.db, app.state.core.guardian, scheduler_closing))
    logger.info("NEXUS Foundation initialized")
    try:
        yield
    finally:
        scheduler_closing.set()
        await scheduler
        await backup_scheduler
        app.state.metacognition.clear()
        logger.info("NEXUS Foundation stopped")

app = FastAPI(title="NEXUS Foundation", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

@app.middleware("http")
async def local_boundary(request: Request, call_next):
    if request.headers.get("origin") is not None:
        logger.warning("Rejected browser-origin request")
        return JSONResponse(status_code=403, content={"detail": "Local native clients only"})
    if request.url.path == "/health" or request.url.path.startswith("/api/v1/"):
        supplied = request.headers.get("authorization", "")
        if not secrets.compare_digest(supplied.encode("utf-8"), ("Bearer " + request.app.state.token).encode("ascii")):
            logger.warning("Rejected unauthenticated Foundation request")
            return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
    try:
        response = await call_next(request)
    except sqlite3.Error:
        return JSONResponse(status_code=503, content={"detail": "Local database unavailable"})
    logger.info("Foundation request method=%s status=%s", request.method, response.status_code)
    return response

@app.get("/health")
def health():
    try:
        app.state.core.guardian.require("health.read")
    except PermissionError:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        check_schema(app.state.db)
    except (OSError, ValueError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok", "version": VERSION, "database": "ok"}

app.include_router(intelligence_router)

app.include_router(memory_router)

app.include_router(guardian_router)

app.include_router(agents_router)

app.include_router(learning_router)

app.include_router(resources_router)

app.include_router(integrations_router)

app.include_router(research_router)

app.include_router(skills_router)

app.include_router(projects_router)

app.include_router(cognition_router)

app.include_router(metacognition_router)

app.include_router(advanced_memory_router)

app.include_router(model_router)

app.include_router(home_timeline_router)
app.include_router(local_update_router)

app.include_router(spectral_seal_router)
app.include_router(backups_router)
app.include_router(evolution_router)
