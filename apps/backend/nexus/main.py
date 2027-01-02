from contextlib import asynccontextmanager
import asyncio
import logging
import os
import sqlite3
import secrets

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from nexus.agenda_scheduler import ReminderScheduler, router as agenda_reminder_router
from nexus.agenda_api import router as legacy_agenda_router
from nexus.local_credentials import backend_credential, data_root
from nexus.core import Core
from nexus.compute_api import router as compute_router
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
from nexus.strategic_alignment import router as strategy_router
from nexus.daily_journal import router as journal_router, startup_retention
from nexus.skills import SkillStore
from nexus.skills_api import router as skills_router
from nexus.research import ResearchEngine, ResearchStore
from nexus.research_api import router as research_router
from nexus.schema import check_schema, initialize_schema
from nexus.integrations import Registry
from nexus.integrations_api import router as integrations_router
from nexus.robotics_simulation import router as robotics_router
from nexus.resources_api import router as resources_router, recent_gpu_devices
from nexus.self_maintenance_api import router as self_maintenance_router
from nexus.operational_monitor import OperationalMonitor
from nexus.learning import LearningStore
from nexus.knowledge_scheduler import KnowledgeReviewScheduler
from nexus.knowledge_review_summary import summarize as summarize_import_review
from nexus.knowledge_index_scheduler import IndexScheduler
from nexus.learning_api import router as learning_router
from nexus.knowledge_import_api import router as knowledge_import_router
from nexus.chat_upload_api import router as chat_upload_router
from nexus.agents import AgentTasks
from nexus.agents_api import router as agents_router
from nexus.guardian import RuntimeGuardian, Policy
from nexus.guardian_storage import open_guardian
from nexus.managed_guardian import managed_identity
from contextlib import closing
from nexus.guardian_api import router as guardian_router
from nexus.home_timeline import router as home_timeline_router
from nexus.local_update_api import router as local_update_router
from nexus.memory import MemoryStore
from nexus.memory_api import router as memory_router
from nexus.intelligence import router as intelligence_router
from nexus.developer_api import router as developer_router
from nexus.developer_startup import StartupValidation
from nexus.inference_admission import InferenceReservationMiddleware

logger = logging.getLogger("nexus")
VERSION = "1.1.0"

@asynccontextmanager
async def lifespan(app: FastAPI):
    root = data_root()
    managed = managed_identity(root)
    with backend_credential(root, serving=True) as token:
        app.state.token = token
        async with foundation_services(app, root, managed=managed):
            yield


@asynccontextmanager
async def foundation_services(app, root, *, managed=None):
    mode = os.environ.get("NEXUS_SESSION_MODE", "offline" if managed else "balanced")
    app.state.release_sha = managed.release_sha if managed else None
    if mode not in {"economy", "balanced", "performance", "offline", "private", "development"}:
        raise ValueError("Unknown Foundation session mode")
    app.state.session_mode = mode
    approvals = {"system.execute", "files.write", "network.external"}
    if mode in {"offline", "private"}:
        approvals.remove("network.external")
    app.state.compute_jobs = {}
    app.state.maintenance_instance = secrets.token_hex(16)
    app.state.strategy_session = secrets.token_hex(16)
    app.state.journal_session = secrets.token_hex(16)
    app.state.db = root / "nexus.db"
    policy = Policy(
        allowed=frozenset({"compute.read", "compute.run", "compute.cancel", "maintenance.backup.prune", "maintenance.cleanup.preview",
                           "health.read", "models.read", "models.configure", "models.embed", "chat.generate", "vision.analyze", "documents.read", "workspace.export", "workspace.preview", "workspace.read", "workspace.write", "agenda.read", "agenda.write", "agenda.notify", "memory.read", "voice.capture", "voice.speak", "screen.capture", "folder.select", "camera.preview", "sensor.environment.read",
                           "memory.write", "memory.delete", "guardian.read", "guardian.stop", "guardian.resume", "agents.read", "agents.write", "agents.run", "agents.cancel", "learning.read", "learning.write", "learning.review", "resources.read", "maintenance.backup.create", "maintenance.backup.recover", "linux.diagnostics.read", "integrations.read", "integrations.write", "integrations.invoke", "robotics.simulate", "research.read", "research.capture", "research.delete", "skills.read", "skills.propose", "skills.evaluate", "skills.review", "skills.activate", "skills.run", "projects.read", "projects.propose", "projects.review", "projects.control", "projects.run", "cognition.analyze", "cognition.read", "cognition.write", "metacognition.review", "developer.read", "developer.records.write"}),
        approval_required=frozenset(approvals)
    )
    # Open the authoritative, pre-provisioned security store before touching
    # application schema. Failure must not fall back to legacy permissions.
    guardian = open_guardian(managed.security_root, policy) if managed else None
    initialize_schema(app.state.db)
    if managed:
        # The embedded Guardian is retained for schema compatibility only.
        # A data-only copy must not implicitly revive an active legacy policy.
        with closing(sqlite3.connect(app.state.db.as_uri()+"?mode=rw", uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (1,):
                db.rollback()
            else:
                db.execute("UPDATE guardian_state SET stopped=1 WHERE id=1")
                if db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() != (1,):
                    raise PermissionError("Embedded Guardian stop was not persisted")
    app.state.memory = MemoryStore(app.state.db)
    app.state.memory.initialize()
    app.state.advanced_memory = AdvancedMemory(app.state.db)
    app.state.model_catalog = ModelCatalog(app.state.db)
    app.state.model_catalogs = {provider: ModelCatalog(app.state.db, provider)
                                for provider in ("llamacpp", "localai")}
    app.state.learning = LearningStore(app.state.db)
    app.state.skills = SkillStore(app.state.db)
    app.state.projects = ProjectStore(app.state.db)
    startup_retention(app.state.db)
    app.state.cognition = CognitionStore(app.state.db)
    app.state.metacognition = ReviewSessions()
    app.state.research = ResearchEngine(ResearchStore(app.state.db))
    app.state.integrations = Registry(app.state.db)
    agents = AgentTasks(app.state.db)
    app.state.agents = agents
    app.state.core = Core(guardian=guardian or RuntimeGuardian(app.state.db, policy))
    if managed and managed_identity(root) != managed:
        raise PermissionError("Managed release changed during initialization")
    app.state.core.events.publish("ready", {"version": VERSION})
    logger.info("NEXUS Foundation initialized")
    app.state.agenda_scheduler = ReminderScheduler(app.state.db, app.state.core.guardian)
    app.state.agenda_scheduler.thread.start()
    app.state.operational_monitor = OperationalMonitor(
        app.state.db, app.state.core.guardian, recent_gpu_devices, enabled=mode != "private",
        history_version=VERSION)
    app.state.developer_startup = StartupValidation(root, app.state.core.guardian,
        app.state.release_sha, enabled=mode != "private", recurring=True)
    from nexus.knowledge_upload import Uploads
    app.state.knowledge_uploads = Uploads(app.state.core.guardian, directory=app.state.db.parent,
                                         enabled=mode != "private")
    from nexus.chat_upload import ChatUploads
    from nexus.chat_upload_handoff import cleanup_loop
    app.state.chat_uploads = ChatUploads(app.state.core.guardian, directory=app.state.db.parent,
                                        enabled=mode != "private")
    app.state.knowledge_scheduler = KnowledgeReviewScheduler(
        app.state.learning, app.state.core.guardian, enabled=mode != "private",
        import_audit=summarize_import_review)
    from nexus.knowledge_index_runtime import run_refresh
    from nexus.intelligence import background_busy, active_generations
    app.state.knowledge_index_scheduler = IndexScheduler(
        app.state.core.guardian, lambda config, epoch: run_refresh(app, config, epoch),
        background_busy, lambda: bool(active_generations),
        enabled=mode not in {"private", "economy"})
    cleanup_task = asyncio.create_task(cleanup_loop(app.state.chat_uploads))
    knowledge_cleanup_task = asyncio.create_task(cleanup_loop(app.state.knowledge_uploads))
    try:
        if app.state.knowledge_scheduler.enabled:
            app.state.knowledge_scheduler.thread.start()
        app.state.developer_startup.start()
        if app.state.operational_monitor.enabled:
            app.state.operational_monitor.thread.start()
        yield
    finally:
        cleanup_task.cancel()
        knowledge_cleanup_task.cancel()
        await asyncio.gather(cleanup_task, knowledge_cleanup_task, return_exceptions=True)
        agents.close()
        app.state.chat_uploads.close()
        app.state.knowledge_uploads.close()
        await app.state.knowledge_index_scheduler.close()
        app.state.knowledge_scheduler.close()
        app.state.developer_startup.close()
        app.state.operational_monitor.closed.set()
        if app.state.operational_monitor.thread.ident is not None:
            app.state.operational_monitor.thread.join()
        app.state.agenda_scheduler.closed.set()
        app.state.agenda_scheduler.thread.join()
        app.state.metacognition.clear()
        logger.info("NEXUS Foundation stopped")

app = FastAPI(title="NEXUS Foundation", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
# The local authentication middleware below remains outside this gate.
app.add_middleware(InferenceReservationMiddleware)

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
    result = {"status": "ok", "version": VERSION, "database": "ok"}
    if getattr(app.state, "release_sha", None) is not None:
        result["release_sha"] = app.state.release_sha
    return result

app.include_router(intelligence_router)
app.include_router(compute_router)

app.include_router(memory_router)

app.include_router(guardian_router)

app.include_router(agents_router)

app.include_router(learning_router)
app.include_router(knowledge_import_router)
app.include_router(chat_upload_router)

app.include_router(resources_router)
app.include_router(self_maintenance_router)
app.include_router(agenda_reminder_router)
app.include_router(legacy_agenda_router)

app.include_router(integrations_router)
app.include_router(robotics_router)

app.include_router(research_router)

app.include_router(skills_router)

app.include_router(projects_router)
app.include_router(strategy_router)
app.include_router(journal_router)

app.include_router(cognition_router)

app.include_router(metacognition_router)

app.include_router(advanced_memory_router)

app.include_router(model_router)

app.include_router(home_timeline_router)
app.include_router(local_update_router)
app.include_router(developer_router)

from nexus.workspace_api import router as workspace_router
app.include_router(workspace_router)

from nexus.workspace_collections import router as workspace_collections_router
app.include_router(workspace_collections_router)
