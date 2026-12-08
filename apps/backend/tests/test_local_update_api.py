from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from nexus import local_update_api


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(local_update_api, 'state_dir', lambda: tmp_path / 'absent')
    app = FastAPI()
    app.include_router(local_update_api.router)
    class Guardian:
        allowed = True
        def require(self, action):
            assert action == 'guardian.read'
            if not self.allowed:
                raise PermissionError(action)
    guardian = Guardian()
    app.state.core = SimpleNamespace(guardian=guardian)
    return TestClient(app), guardian


def test_read_only_routes(client):
    http, _ = client
    response = http.get('/api/v1/local-update/status')
    assert response.status_code == 200
    assert response.json() == {'local': {'state':'unavailable'}, 'remote': {'state':'unavailable'}, 'automatic_installation_enabled': False}
    assert http.get('/api/v1/local-update/timeline').json() == {'days':7, 'events':[]}
    assert http.get('/api/v1/local-update/timeline?limit=1001').status_code == 422
    assert http.post('/api/v1/local-update/status').status_code == 405


def test_guardian_denial(client):
    http, guardian = client
    guardian.allowed = False
    for route in ('status','timeline'):
        assert http.get('/api/v1/local-update/' + route).status_code == 403


@pytest.mark.parametrize("route", ["status", "timeline"])
def test_read_revocation_before_publication(client, monkeypatch, route):
    http, guardian = client
    def revoke(*args, **kwargs):
        guardian.allowed = False
        return {} if route == "status" else []
    monkeypatch.setattr(local_update_api, "monitor_status" if route == "status" else "recent_events", revoke)
    assert http.get("/api/v1/local-update/" + route).status_code == 403


def test_invalid_journal_returns_bounded_error(client, monkeypatch):
    import sqlite3
    http, _ = client
    def invalid(*args):
        raise sqlite3.DatabaseError("private details")
    monkeypatch.setattr(local_update_api, "recent_events", invalid)
    response = http.get("/api/v1/local-update/timeline")
    assert response.status_code == 503
    assert response.json() == {"detail": "Local update journal unavailable"}
