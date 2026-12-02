"""Integration of recovery learning with the real Foundation application."""
import json
from uuid import uuid4

from fastapi.testclient import TestClient

from nexus.main import app
from nexus.selfdev_correction import _digest
from nexus import selfdev_startup_bridge as bridge


def recovery_body():
    proposal_id, candidate_session = str(uuid4()), str(uuid4())
    proposal = dict(kind='experience', content='Experiência sintética de recuperação para teste.',
                    source=f'selfdev:recovery:{proposal_id}:{candidate_session}', confidence=0.5)
    draft = dict(proposal=proposal, draft_sha256=_digest(proposal), comparison_sha256='a'*64,
                 review_required=True, persisted=False, improvement_verified=False,
                 promotion_authorized=False)
    digest = _digest(draft)
    return dict(record=json.dumps(dict(draft=draft, record_sha256=digest)),
                expected_record_sha256=digest, proposal_id=proposal_id,
                candidate_session=candidate_session, confirmed=True)


def test_recovery_import_through_foundation_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path))
    # No connection to a real administrator-provisioned maintenance service.
    monkeypatch.setattr(bridge, 'SOCKET_PATH', tmp_path/'missing.sock')
    body = recovery_body()
    url = '/api/v1/learning/proposals/import-recovery'
    proposals = '/api/v1/learning/proposals'
    memories = '/api/v1/memories/export'
    availability = '/api/v1/agents/availability'

    with TestClient(app, base_url='http://127.0.0.1') as client:
        assert client.post(url, json=body).status_code == 401
        client.headers['Authorization'] = 'Bearer ' + (tmp_path/'nexus/foundation/api-token').read_text()
        assert client.post(url, json=body, headers={'Origin': 'http://localhost'}).status_code == 403
        assert client.post(url, json=dict(body, confirmed=False)).status_code == 403
        assert client.post(url, json=dict(body, expected_record_sha256='0'*64)).status_code == 422
        assert client.get(proposals).json() == []
        assert client.get(memories).json() == []

        controls = dict(kind='area', name='coding', enabled=False)
        assert client.put(availability, json=controls).status_code == 200
        assert client.post(url, json=body).status_code == 403
        assert client.put(availability, json=dict(controls, enabled=True)).status_code == 200
        assert client.post('/api/v1/guardian/stop').status_code == 200
        assert client.post(url, json=body).status_code == 403
        assert client.post('/api/v1/guardian/resume').status_code == 200
        assert client.get(proposals).json() == []

        response = client.post(url, json=body)
        assert response.status_code == 200, response.text
        result = response.json()
        item = result['proposal']['id']
        assert result['created'] is True and result['memory_written'] is False
        assert result['proposal']['state'] == 'pending'
        assert client.get(memories).json() == []
        duplicate = client.post(url, json=body)
        assert duplicate.status_code == 200 and duplicate.json()['created'] is False
        assert [row['id'] for row in client.get(proposals).json()] == [item]
        review = client.post(proposals+'/'+item+'/review', json=dict(decision='approved', note='Synthetic test review'))
        assert review.status_code == 200 and review.json()['state'] == 'approved'
        saved = client.get(memories).json()
        assert len(saved) == 1 and saved[0]['source'] == 'learning:'+item
        assert body['expected_record_sha256'] in saved[0]['content']
        assert client.post(url, json=body).json()['proposal']['state'] == 'approved'
        assert client.get(memories).json() == saved
