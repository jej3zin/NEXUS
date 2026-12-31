"""ASGI admission for reviewed managed HTTP inference paths.

Hold the shared file lease until the response body (including streams) and
endpoint work finish. Control/status/cancellation routes do not acquire it.
This is one layer; native controllers and direct provider paths still require
their own admission before the G6 supervisor may be enabled.
"""
from contextlib import ExitStack
import re

from starlette.responses import JSONResponse

from nexus.agent_budget import GenerationBusy, inference_slot
from nexus.inference_reservation import InferenceBusy, normal_inference
from nexus.managed_guardian import managed_identity

PREFIX = "/api/v1"
POST_EXACT = frozenset({
    "/agents/dots/dispatch",
    "/chat", "/compute/jobs", "/model-router/generate", "/model-router/embed",
    "/advanced-memory/index/rebuild", "/advanced-memory/index/refresh", "/advanced-memory/hybrid",
    "/advanced-memory/index/chunks/refresh", "/advanced-memory/index/chunks/search",
    "/advanced-memory/index/chunks/search-global",
    "/cognition/propose", "/projects/preview", "/skills/suggest",
    "/metacognition/critique", "/developer/proposals",
})
POST_PATTERNS = (
    re.compile(r"/agents/tasks/[^/]+/(?:plan|run)"),
    re.compile(r"/agents/evaluations/[^/]+"),
    re.compile(r"/skills/[^/]+/[^/]+/(?:compare|evaluate|run)"),
    re.compile(r"/integrations/[^/]+/invoke"),
)


def requires_inference_lease(method, path):
    if not isinstance(path, str) or not path.startswith(PREFIX + "/"):
        return False
    path = path[len(PREFIX):].rstrip("/")
    if method == "GET":
        return path == "/memories/semantic"
    if method != "POST":
        return False
    return path in POST_EXACT or any(pattern.fullmatch(path) for pattern in POST_PATTERNS)


class InferenceReservationMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope["type"] != "http"
                or not requires_inference_lease(scope.get("method"), scope.get("path"))):
            await self.app(scope, receive, send)
            return
        state = scope["app"].state
        sha = getattr(state, "release_sha", None)
        # Disposable profiles (including the G6 guest) must not adopt the
        # managed host lease or touch its state.
        with ExitStack() as stack:
            try:
                if sha is not None:
                    root = state.db.parent
                    identity = managed_identity(root)
                    if identity is None or identity.release_sha != sha:
                        raise PermissionError("Managed inference identity unavailable")
                    stack.enter_context(normal_inference(root.parents[3]))
                if scope["method"] == "POST" and scope["path"].rstrip("/") == PREFIX + "/chat":
                    stack.enter_context(inference_slot(state.db, chat=True))
            except GenerationBusy:
                response = JSONResponse(status_code=429, content={
                    "detail": "Generation already running", "reason": "specialist_busy",
                })
            except InferenceBusy:
                response = JSONResponse(status_code=409, content={
                    "detail": "Local inference reserved for G6 or recovery",
                    "reason": "endurance_reserved",
                })
            except (OSError, ValueError, RuntimeError):
                response = JSONResponse(status_code=503, content={
                    "detail": "Local inference admission unavailable",
                })
            else:
                # Do not catch endpoint exceptions or attempt a second
                # response if a streaming response already started.
                await self.app(scope, receive, send)
                return
            await response(scope, receive, send)
