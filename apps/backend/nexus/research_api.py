"""Research routes; same-user authenticated native clients only."""
from uuid import UUID
import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from nexus.intelligence import authorize
from nexus.research import DOCUMENTS, capture_document, plan_files, execute_plan
from nexus.research import RELEASE_SOURCES, capture_latest_release
from nexus.research_analysis import analyze, draft_summary

router = APIRouter(prefix="/api/v1/research")


class Capture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(min_length=1, max_length=100)
    repo: str = Field(min_length=1, max_length=100)
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    filename: str = Field(min_length=1, max_length=120)
    confirmed: StrictBool


class Knowledge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=14000)


@router.post("/evidence", status_code=201)
async def capture(body: Capture, request: Request):
    authorize(request, "research.capture")
    try:
        return await request.app.state.research.capture(request.app.state.core.guardian, **body.model_dump())
    except PermissionError:
        raise HTTPException(403, "Research denied or revoked")
    except ValueError:
        raise HTTPException(422, "Invalid source, response or research limit")
    except (httpx.HTTPError, OSError, TimeoutError):
        raise HTTPException(503, "Research source unavailable")


@router.get("/evidence")
def list_evidence(request: Request):
    authorize(request, "research.read")
    return request.app.state.research.store.list()


@router.get("/evidence/{item}")
def get_evidence(item: UUID, request: Request):
    authorize(request, "research.read")
    value = request.app.state.research.store.get(str(item))
    if value is None:
        raise HTTPException(404, "Unknown evidence")
    return value


@router.delete("/evidence/{item}")
def delete_evidence(item: UUID, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "research.delete")
        if not request.app.state.research.store.delete(str(item)):
            raise HTTPException(404, "Unknown evidence")
    return {"deleted": True}


@router.post("/evidence/{item}/propose", status_code=201)
def propose(item: UUID, body: Knowledge, request: Request):
    try:
        return request.app.state.research.propose(request.app.state.core.guardian,
                                                  request.app.state.learning, str(item), body.summary)
    except PermissionError:
        raise HTTPException(403, "Proposal denied")
    except KeyError:
        raise HTTPException(404, "Unknown evidence")
    except ValueError:
        raise HTTPException(422, "Invalid proposal")


class ReleaseCapture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(min_length=1, max_length=40)
    confirmed: StrictBool


@router.get("/releases")
def release_sources(request: Request):
    authorize(request, "research.read")
    return [{"key": key, "repository": repo} for key, repo in RELEASE_SOURCES.items()]


@router.post("/releases", status_code=201)
async def release(body: ReleaseCapture, request: Request):
    authorize(request, "research.capture")
    if request.app.state.session_mode in {"offline", "private"}:
        raise HTTPException(403, "Network disabled in this session")
    try:
        return await capture_latest_release(request.app.state.research,
                                            request.app.state.core.guardian, **body.model_dump())
    except PermissionError:
        raise HTTPException(403, "Research denied or revoked")
    except (ValueError, UnicodeError):
        raise HTTPException(422, "Invalid release source or response")
    except (httpx.HTTPError, OSError, TimeoutError):
        raise HTTPException(503, "Release source unavailable")


class DocumentCapture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(min_length=1, max_length=40)
    confirmed: StrictBool


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(min_length=1, max_length=100)
    repo: str = Field(min_length=1, max_length=100)
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    files: list[str] = Field(min_length=1, max_length=3)


class ExecutePlan(Plan):
    confirmed: StrictBool


@router.get("/documents")
def documents(request: Request):
    authorize(request, "research.read")
    return [{"key": key, "url": url, "filename": filename} for key, (url, filename) in DOCUMENTS.items()]


@router.post("/documents", status_code=201)
async def document(body: DocumentCapture, request: Request):
    authorize(request, "research.capture")
    try:
        return await capture_document(request.app.state.research, request.app.state.core.guardian, **body.model_dump())
    except PermissionError:
        raise HTTPException(403, "Research denied or revoked")
    except ValueError:
        raise HTTPException(422, "Invalid documentation or research limit")
    except (httpx.HTTPError, OSError, TimeoutError):
        raise HTTPException(503, "Documentation unavailable")


@router.post("/plans")
def plan(body: Plan, request: Request):
    authorize(request, "research.read")
    try:
        return plan_files(**body.model_dump())
    except ValueError:
        raise HTTPException(422, "Invalid research plan")


@router.post("/plans/run")
async def run_plan(body: ExecutePlan, request: Request):
    authorize(request, "research.capture")
    try:
        return await execute_plan(request.app.state.research, request.app.state.core.guardian, **body.model_dump())
    except PermissionError:
        raise HTTPException(403, "Research denied or revoked")
    except ValueError:
        raise HTTPException(422, "Invalid plan or source; completed evidence may remain")
    except (httpx.HTTPError, OSError, TimeoutError):
        raise HTTPException(503, "Research interrupted; completed evidence may remain")


@router.get("/evidence/{item}/analysis")
def analyze_evidence(item: UUID, request: Request):
    authorize(request, "research.read")
    store = request.app.state.research.store
    evidence = store.get(str(item))
    if evidence is None:
        raise HTTPException(404, "Unknown evidence")
    report = analyze(evidence, store)
    return {"report": report, "draft_summary": draft_summary(report)}

class Discovery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = Field(default="wikipedia", pattern=r"^(wikipedia|github|x|youtube)$")
    language: str = Field(pattern=r"^(pt|en|es|fr|de|ja)$")
    query: str = Field(min_length=1, max_length=160)
    confirmed: StrictBool


@router.get("/sources")
def discovery_sources(request: Request):
    authorize(request, "research.read")
    from nexus.research_discovery import provider_catalog
    return provider_catalog()


@router.post("/discover")
async def discover_sources(body: Discovery, request: Request):
    authorize(request, "research.capture")
    if request.app.state.session_mode in {"offline", "private"}:
        raise HTTPException(403, "Network disabled in this session")
    from nexus.research_discovery import discover
    try:
        return await discover(request.app.state.research, request.app.state.core.guardian,
                              **body.model_dump())
    except PermissionError:
        raise HTTPException(403, "Discovery denied or revoked")
    except (ValueError, UnicodeError):
        raise HTTPException(422, "Invalid discovery query or response")
    except (httpx.HTTPError, OSError, TimeoutError):
        raise HTTPException(503, "Discovery source unavailable")


class SourceComparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    providers: list[str] = Field(min_length=2, max_length=4)
    language: str = Field(pattern=r"^(pt|en|es|fr|de|ja)$")
    query: str = Field(min_length=1, max_length=160)
    confirmed: StrictBool


@router.post("/compare")
async def compare_public_sources(body: SourceComparison, request: Request):
    authorize(request, "research.capture")
    if request.app.state.session_mode in {"offline", "private"}:
        raise HTTPException(403, "Network disabled in this session")
    from nexus.research_comparison import compare_sources
    try:
        return await compare_sources(request.app.state.research, request.app.state.core.guardian,
                                     **body.model_dump())
    except PermissionError:
        raise HTTPException(403, "Comparison denied or revoked")
    except (ValueError, UnicodeError):
        raise HTTPException(422, "Invalid comparison parameters")
    except (httpx.HTTPError, OSError, TimeoutError):
        raise HTTPException(503, "Comparison unavailable")
