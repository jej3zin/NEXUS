import asyncio
from hashlib import sha256
import json
from uuid import uuid4

import httpx
import pytest

from nexus import selfdev_model_route as routing
from nexus import selfdev_model_correction as generation

MIB = 1024 * 1024


@pytest.fixture
def case(tmp_path, monkeypatch):
    path = 'apps/backend/nexus/example.py'
    file = tmp_path / path
    file.parent.mkdir(parents=True)
    file.write_bytes(b'x = 1\n')
    profile = dict(name='local:small', digest='a'*64, tasks=['coding'], context_tokens=4096,
                   quantization='Q4', device='cpu', ram_mib=1024, vram_mib=0, quality=3, latency=3)
    second = dict(profile, name='local:large', digest='b'*64, quality=5, ram_mib=4096)
    state = dict(calls=[], ram=3072*MIB, installed=[dict(name=p['name'], digest=p['digest']) for p in (profile, second)])

    async def handler(req):
        state['calls'].append(req)
        if req.url.path == '/api/tags':
            return httpx.Response(200, json={'models':state['installed']})
        if req.url.path == '/api/show':
            return httpx.Response(200, json={'capabilities':['completion']})
        if req.url.path == '/api/chat':
            body = json.loads(req.content)
            assert body['options']['num_gpu'] == 0
            return httpx.Response(200, json=dict(model=body['model'], done=True, done_reason='stop',
                message={'content':'{"before":"x = 1","after":"x = 2"}'}))
        pytest.fail('unexpected path')

    def client():
        return httpx.AsyncClient(base_url=generation.ENDPOINT, transport=httpx.MockTransport(handler),
                                 trust_env=False, follow_redirects=False)
    monkeypatch.setattr(routing, '_client', client)
    monkeypatch.setattr(generation, '_client', client)

    class Guardian:
        def require(self, action):
            assert action in (routing.ACTION, generation.ACTION)
    inputs = dict(profiles=[profile,second], resources=lambda:{'ram':{'available':state['ram']}},
                  source=tmp_path, manifest={path:sha256(file.read_bytes()).hexdigest()}, allowed_paths={path},
                  path=path, baseline=dict(session=str(uuid4()), revision='c'*40, state='failed',
                  checks={'backend':'failed'}, started='2026-11-30T12:00:00+00:00', ended='2026-11-30T12:00:01+00:00'),
                  objective='Investigate')
    return Guardian(), inputs, state


def run(case):
    return asyncio.run(routing.suggest_routed(case[0], **case[1]))


def test_routes_to_fitting_cpu_model(case):
    result = run(case)
    assert result['model'] == 'local:small'
    assert result['routing']['budget_ram_mib'] == 2560
    assert result['routing']['task'] == 'coding'
    assert result['routing']['estimates_only'] and not result['routing']['automatic_execution']
    assert not result['approved'] and not result['materialized']


def test_quality_prefers_higher_quality_when_admitted(case):
    case[2]['ram'] = 8192*MIB
    case[1]['preference'] = 'quality'
    assert run(case)['model'] == 'local:large'


@pytest.mark.parametrize('reason', ['ram','unknown_ram','planning','context','digest','cloud','gpu','unreviewed','duplicate'])
def test_no_fallback_without_matching_approved_profile(case, reason):
    _, inputs, state = case
    inputs['profiles'] = inputs['profiles'][:1]
    p = inputs['profiles'][0]
    if reason == 'ram': state['ram'] = 512*MIB
    elif reason == 'unknown_ram': state['ram'] = None
    elif reason == 'planning': p['tasks'] = ['planning']
    elif reason == 'context': p['context_tokens'] = 2048
    elif reason == 'digest': p['digest'] = 'e'*64
    elif reason == 'cloud': p['name'] = 'local:cloud'
    elif reason == 'gpu': p.update(device='gpu', vram_mib=1024)
    elif reason == 'unreviewed': inputs['profiles'] = []
    else: inputs['profiles'].append(dict(p))
    with pytest.raises((PermissionError,ValueError)):
        run(case)
    assert not any(r.url.path == '/api/chat' for r in state['calls'])


def test_ram_rechecked_before_generation(case):
    values = iter([3072*MIB, 512*MIB])
    case[1]['resources'] = lambda:{'ram':{'available':next(values)}}
    with pytest.raises(PermissionError, match='RAM'):
        run(case)
    assert not any(r.url.path == '/api/chat' for r in case[2]['calls'])


def test_digest_change_after_selection_denies_inference(case):
    def resources():
        case[2]['installed'][0]['digest'] = 'e'*64
        return {'ram':{'available':3072*MIB}}
    case[1]['resources'] = resources
    with pytest.raises(PermissionError, match='digest'):
        run(case)
    assert not any(r.url.path == '/api/chat' for r in case[2]['calls'])


def test_revoked_route_permission(case):
    def require(action):
        if action == routing.ACTION:
            raise PermissionError('denied')
    case[0].require = require
    with pytest.raises(PermissionError):
        run(case)
    assert not case[2]['calls']
