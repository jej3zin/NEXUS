import asyncio
from types import SimpleNamespace

import pytest

from nexus import inference_admission as admission
from nexus.inference_reservation import InferenceBusy, endurance_reservation

RUN = "d"*32
SHA = "a"*40


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/v1/chat"),
    ("POST", "/api/v1/chat/"),
    ("POST", "/api/v1/compute/jobs"),
    ("POST", "/api/v1/model-router/generate"),
    ("POST", "/api/v1/model-router/embed"),
    ("POST", "/api/v1/advanced-memory/index/rebuild"),
    ("POST", "/api/v1/advanced-memory/hybrid"),
    ("POST", "/api/v1/agents/tasks/fixture/plan"),
    ("POST", "/api/v1/agents/dots/dispatch"),
    ("POST", "/api/v1/agents/dots/dispatch/"),
    ("POST", "/api/v1/agents/evaluations/planner"),
    ("POST", "/api/v1/projects/preview"),
    ("POST", "/api/v1/cognition/propose"),
    ("POST", "/api/v1/skills/suggest"),
    ("POST", "/api/v1/skills/example/1/compare"),
    ("POST", "/api/v1/metacognition/critique"),
    ("POST", "/api/v1/developer/proposals"),
    ("POST", "/api/v1/integrations/fixture/invoke"),
    ("GET", "/api/v1/memories/semantic"),
])
def test_model_workload_routes(method, path):
    assert admission.requires_inference_lease(method, path)


@pytest.mark.parametrize("method,path", [
    ("GET", "/health"), ("GET", "/api/v1/guardian/status"),
    ("POST", "/api/v1/guardian/stop"), ("POST", "/api/v1/guardian/resume"),
    ("POST", "/api/v1/chat/fixture/cancel"),
    ("POST", "/api/v1/compute/jobs/fixture/cancel"),
    ("POST", "/api/v1/agents/tasks/fixture/cancel"),
    ("POST", "/api/v1/agents/dots/permissions/fixture/revoke"),
    ("GET", "/api/v1/projects/fixture/delegations"),
    ("GET", "/api/v1/developer/startup"),
    ("GET", "/api/v1/model-router/catalog"),
    ("POST", "/api/v1/memories"), ("GET", "/api/v1/memories/search"),
    ("POST", "/api/v1-other/chat"),
])
def test_controls_and_noninference_remain_available(method, path):
    assert not admission.requires_inference_lease(method, path)


@pytest.fixture
def profile(tmp_path, monkeypatch):
    managed = tmp_path/"managed"
    managed.mkdir(mode=0o700)
    root = managed/"state"/SHA/"nexus/foundation"
    root.mkdir(parents=True)
    monkeypatch.setattr(admission, "managed_identity",
                        lambda path: SimpleNamespace(release_sha=SHA))
    state = SimpleNamespace(release_sha=SHA, db=root/"nexus.db")
    scope = {"type": "http", "method": "POST", "path": "/api/v1/chat",
             "app": SimpleNamespace(state=state)}
    return managed, scope


def call(app, scope):
    sent = []

    async def send(message):
        sent.append(message)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    asyncio.run(admission.InferenceReservationMiddleware(app)(scope, receive, send))
    return sent


def test_lease_survives_stream_body(profile):
    managed, scope = profile

    async def stream(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        for more in (True, False):
            with pytest.raises(InferenceBusy):
                with endurance_reservation(managed, RUN):
                    pytest.fail("Inference stream lost its lease")
            await asyncio.sleep(0)
            await send({"type": "http.response.body", "body": b"x", "more_body": more})

    assert call(stream, scope)[0]["status"] == 200
    with endurance_reservation(managed, RUN) as (_, finish):
        finish(cleanup_verified=True)


def test_reserved_http_work_rejected_but_controls_available(profile):
    managed, scope = profile

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    with endurance_reservation(managed, RUN) as (_, finish):
        assert call(app, scope)[0]["status"] == 409
        assert call(app, scope | {"path": "/api/v1/guardian/stop"})[0]["status"] == 200
        finish(cleanup_verified=True)


def test_disposable_guest_never_adopts_host_lease(profile):
    managed, scope = profile
    scope["app"].state.release_sha = None

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})

    with endurance_reservation(managed, RUN) as (_, finish):
        assert call(app, scope)[0]["status"] == 200
        finish(cleanup_verified=True)


def test_chunk_routes_require_managed_inference_lease():
    from nexus.inference_admission import requires_inference_lease
    for suffix in ("refresh", "search", "search-global"):
        assert requires_inference_lease("POST", "/api/v1/advanced-memory/index/chunks/" + suffix)


def test_reservation_precedes_dot_consent_queue_and_inference(profile):
    managed, scope = profile
    dispatch = scope | {"path": "/api/v1/agents/dots/dispatch"}
    calls = []

    async def downstream(request, receive, send):
        calls.append(request["path"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    revoke = "/api/v1/agents/dots/permissions/fixture/revoke"
    with endurance_reservation(managed, RUN) as (_, finish):
        assert call(downstream, dispatch)[0]["status"] == 409
        assert calls == []
        assert call(downstream, scope | {"path": revoke})[0]["status"] == 200
        assert calls == [revoke]
        finish(cleanup_verified=True)
    assert call(downstream, dispatch)[0]["status"] == 200
    assert calls == [revoke, dispatch["path"]]

    # Loss of the owner releases its lock but leaves a recovery marker.
    with endurance_reservation(managed, RUN):
        pass
    assert call(downstream, dispatch)[0]["status"] == 409
    assert calls == [revoke, dispatch["path"]]


def test_inflight_dot_excludes_endurance_until_response_finished(profile):
    managed, scope = profile

    async def dispatch(request, receive, send):
        with pytest.raises(InferenceBusy):
            with endurance_reservation(managed, RUN):
                pytest.fail("Exclusive admission while a Dot was in progress")
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    assert call(dispatch, scope | {"path": "/api/v1/agents/dots/dispatch"})[0]["status"] == 200
    with endurance_reservation(managed, RUN) as (_, finish):
        finish(cleanup_verified=True)


@pytest.mark.parametrize("managed_profile", [True, False])
def test_chat_stream_protects_preparation_and_body_from_specialists(profile, managed_profile):
    from nexus.agent_budget import GenerationBusy, inference_slot
    _, scope = profile
    state = scope["app"].state
    if not managed_profile:
        state.release_sha = None

    async def stream(scope, receive, send):
        with pytest.raises(GenerationBusy), inference_slot(state.db):
            pytest.fail("Specialist during preparation")
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await asyncio.sleep(0)
        with pytest.raises(GenerationBusy), inference_slot(state.db):
            pytest.fail("Specialist during streaming")
        await send({"type": "http.response.body", "body": b""})

    assert call(stream, scope)[0]["status"] == 200
    with inference_slot(state.db):
        assert call(stream, scope)[0]["status"] == 429

        async def control(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})

        assert call(control, scope | {"path":"/api/v1/chat/fixture/cancel"})[0]["status"] == 200
        assert call(control, scope | {"path":"/api/v1/guardian/stop"})[0]["status"] == 200
