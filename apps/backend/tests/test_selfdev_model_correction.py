import asyncio
from hashlib import sha256
import json
from uuid import uuid4

import httpx
import pytest

from nexus import selfdev_model_correction as generation

DIGEST = 'a'*64
MODEL = 'qwen2.5:3b'


@pytest.fixture
def case(tmp_path, monkeypatch):
    name = 'apps/backend/nexus/example.py'
    path = tmp_path/name
    path.parent.mkdir(parents=True)
    path.write_bytes(b'x = 1\n')
    state = {'calls': [], 'digest': DIGEST, 'info': {'capabilities':['completion']},
             'reply': {'model':MODEL,'done':True,'done_reason':'stop','message':{'content':'{"before":"x = 1","after":"x = 2"}'}}}
    async def handler(req):
        state['calls'].append(req)
        assert req.url.host == '127.0.0.1'
        if req.url.path == '/api/tags':
            return httpx.Response(200,json={'models':[{'name':MODEL,'digest':state['digest']}]})
        if req.url.path == '/api/show':
            return httpx.Response(200,json=state['info'])
        if req.url.path == '/api/chat':
            if state.get('stall'):
                try:
                    await asyncio.sleep(60)
                finally:
                    state['cancelled'] = True
            return httpx.Response(200,json=state['reply'])
        pytest.fail('Unexpected endpoint')
    monkeypatch.setattr(generation,'_client',lambda: httpx.AsyncClient(base_url=generation.ENDPOINT,transport=httpx.MockTransport(handler),trust_env=False,follow_redirects=False))
    class Guard:
        def require(self, action):
            assert action == generation.ACTION
    inputs = dict(source=tmp_path, manifest={name:sha256(path.read_bytes()).hexdigest()}, allowed_paths={name}, path=name,
                  baseline=dict(session=str(uuid4()),revision='b'*40,state='failed',checks={'backend':'failed'},
                                started='2026-11-30T12:00:00+00:00',ended='2026-11-30T12:00:01+00:00',output='private log'),
                  model=MODEL,digest=DIGEST,objective='Investigate the failure')
    return Guard(), inputs, state, path


def run(case):
    return asyncio.run(generation.suggest_correction(case[0], **case[1]))


def test_suggestion_only(case):
    result = run(case)
    assert result['edits'] == [dict(path=case[1]['path'],before='x = 1',after='x = 2')]
    assert not result['materialized'] and not result['executed'] and not result['approved']
    assert case[3].read_bytes() == b'x = 1\n'
    calls = case[2]['calls']
    assert [r.url.path for r in calls] == ['/api/tags','/api/show','/api/chat','/api/tags','/api/show']
    body = json.loads(calls[2].content)
    assert 'tools' not in body and body['options']['num_predict'] == 512
    assert 'private log' not in str(body)


@pytest.mark.parametrize('change', ['wrong_digest','remote','cloud','scope','changed_source','oversized_source'])
def test_preflight_blocks_generation(case, change):
    _, inputs, state, path = case
    if change == 'wrong_digest':
        state['digest'] = 'c'*64
    elif change == 'remote':
        state['info']['remote_host'] = 'https://example.com'
    elif change == 'cloud':
        inputs['model'] = 'model:cloud'
    elif change == 'scope':
        inputs['allowed_paths'] = set()
    elif change == 'changed_source':
        path.write_bytes(b'changed')
    else:
        path.write_bytes(b'x'*4097)
        inputs['manifest'][inputs['path']] = sha256(path.read_bytes()).hexdigest()
    with pytest.raises((ValueError,PermissionError)):
        run(case)
    assert '/api/chat' not in [r.url.path for r in state['calls']]


@pytest.mark.parametrize('content',['{}','{"before":"absent","after":"x"}',
    '{"before":"x = 1","after":"x = 2","path":"other.py"}',
    '{"before":"x = 1","before":"x = 1","after":"x = 2"}', 'not json'])
def test_invalid_suggestions_denied(case,content):
    case[2]['reply']['message']['content'] = content
    with pytest.raises(ValueError):
        run(case)
    assert case[3].read_bytes() == b'x = 1\n'


def test_tool_call_denied(case):
    case[2]['reply']['message']['tool_calls'] = [{'function':{'name':'shell'}}]
    with pytest.raises(ValueError):
        run(case)


def test_incomplete_generation_denied(case):
    case[2]['reply']['done_reason'] = 'length'
    with pytest.raises(ValueError):
        run(case)


def test_revocation_during_generation(case):
    def check():
        if any(req.url.path == '/api/chat' for req in case[2]['calls']):
            raise PermissionError('revoked')
    case[1]['check'] = check
    with pytest.raises(PermissionError,match='revoked'):
        run(case)


def test_digest_rechecked_after_generation(case):
    def check():
        if any(req.url.path == '/api/chat' for req in case[2]['calls']):
            case[2]['digest'] = 'd'*64
    case[1]['check'] = check
    with pytest.raises(PermissionError,match='digest'):
        run(case)


def test_client_cannot_follow_redirect_or_env():
    async def check():
        async with generation._client() as client:
            assert str(client.base_url) == generation.ENDPOINT
            assert not client.trust_env and not client.follow_redirects
    asyncio.run(check())


def test_response_model_mismatch(case):
    case[2]['reply']['model'] = 'other:local'
    with pytest.raises(ValueError):
        run(case)


def test_pending_io_cancelled_on_revocation(case):
    case[2]['stall'] = True
    checks = []
    def check():
        if any(req.url.path == '/api/chat' for req in case[2]['calls']):
            checks.append(1)
            raise PermissionError('revoked during pending I/O')
    case[1]['check'] = check
    with pytest.raises(PermissionError, match='pending I/O'):
        run(case)
    assert checks and case[2]['cancelled'] is True


def test_total_deadline_cancels_pending_io(case, monkeypatch):
    case[2]['stall'] = True
    monkeypatch.setattr(generation,'DEADLINE',0.1)
    with pytest.raises(TimeoutError):
        run(case)
    assert case[2]['cancelled'] is True
