import asyncio
from hashlib import sha256
import json
import os
import sqlite3
from uuid import uuid4

import httpx
import pytest

from nexus import selfdev_correction_workflow as flow
from nexus import selfdev_model_route as routing
from nexus import selfdev_model_correction as generation
from nexus import selfdev_candidate as materializer
from nexus.self_development import ReviewLedger
from nexus.guardian import RuntimeGuardian, Policy
from nexus.selfdev_comparison import compare_correction, ACTION as COMPARE
from nexus.selfdev_startup import CHECKS


@pytest.fixture
def case(tmp_path, monkeypatch):
    source, destination = tmp_path/'source', tmp_path/'candidates'
    destination.mkdir(mode=0o700)
    name = 'apps/backend/nexus/example.py'
    file = source/name
    file.parent.mkdir(parents=True)
    file.write_bytes(b'x = 1\n')
    guardian = RuntimeGuardian(tmp_path/'guardian.db', Policy(allowed=frozenset({
        flow.ACTION, flow.ROUTE, flow.GENERATE, flow.MATERIALIZE, flow.PROPOSE, COMPARE, 'guardian.stop'})))
    ledger = ReviewLedger(tmp_path/'review.db', allowed_paths=frozenset({name}))
    state = {'calls': [], 'mutate': False}
    model = dict(name='local:small', digest='a'*64, tasks=['coding'], context_tokens=4096,
                 quantization='Q4', device='cpu', ram_mib=1024, vram_mib=0, quality=3, latency=3)
    async def handler(request):
        state['calls'].append(request.url.path)
        if request.url.path == '/api/tags':
            return httpx.Response(200,json={'models':[{'name':model['name'],'digest':model['digest']}]})
        if request.url.path == '/api/show':
            return httpx.Response(200,json={'capabilities':['completion']})
        if state['mutate']:
            file.write_bytes(b'changed after inference')
        return httpx.Response(200,json=dict(model=model['name'],done=True,done_reason='stop',
            message={'content':'{"before":"x = 1","after":"x = 2"}'}))
    def client():
        return httpx.AsyncClient(base_url=generation.ENDPOINT,transport=httpx.MockTransport(handler),trust_env=False,follow_redirects=False)
    monkeypatch.setattr(routing,'_client',client)
    monkeypatch.setattr(generation,'_client',client)
    if os.getuid() == 0:
        os.chown(destination,1000,1000)
        monkeypatch.setattr(materializer.os,'getuid',lambda:1000)
        monkeypatch.setattr(materializer.os,'getresuid',lambda:(1000,)*3)
    inputs = dict(source=source,destination=destination,manifest={name:sha256(file.read_bytes()).hexdigest()},
        allowed_paths={name},path=name,baseline=dict(session=str(uuid4()),revision='b'*40,state='failed',
            checks={'backend':'failed'},started='2026-11-30T12:00:00+00:00',ended='2026-11-30T12:00:01+00:00'),
        profiles=[model],resources=lambda:{'ram':{'available':3*1024**3}},objective='Investigate')
    return guardian,ledger,inputs,state,file


def prepare(case):
    return asyncio.run(flow.prepare_correction(case[0],**case[2]))


def submit(case, prepared, **changes):
    i=case[2]
    args=dict(prepared=prepared,source=i['source'],destination=i['destination'],base_manifest=i['manifest'],
              baseline=i['baseline'],candidate_sha='c'*40,rationale='Review candidate',risk='medium')
    args.update(changes)
    return flow.submit_prepared(case[0],case[1],**args)


def count(case):
    with sqlite3.connect(case[1].database) as db:
        return db.execute('SELECT COUNT(*) FROM selfdev_proposals').fetchone()[0]


def test_real_ledger_preparation_and_comparison(case):
    p=prepare(case)
    assert p['revision'] is None and not p['approved'] and not p['executed']
    assert case[4].read_bytes()==b'x = 1\n' and count(case)==0
    root=case[2]['destination']/p['receipt']['directory']
    assert (root/case[2]['path']).read_bytes()==b'x = 2\n'
    proposal=submit(case,p)
    assert proposal['state']=='pending' and case[1].get(proposal['id'])==proposal
    assert [e['event'] for e in case[1].events(proposal['id'])]==['submitted']
    assert json.loads(proposal['payload']['provenance'])['preparation_receipt_sha256']==p['receipt_sha256']
    # Synthetic candidate summary exercises comparison plumbing, not actual execution.
    candidate=dict(session=str(uuid4()),revision='c'*40,state='passed',checks={k:'passed' for k in CHECKS},
                   started='2026-11-30T12:00:02+00:00',ended='2026-11-30T12:00:03+00:00')
    result=compare_correction(case[0],proposal,baseline=case[2]['baseline'],candidate=candidate,
        base_manifest=case[2]['manifest'],candidate_manifest=p['manifest'])
    assert result['assessment']=='reported_recovery' and not result['improvement_verified']
    assert case[1].get(proposal['id'])['state']=='pending'


def test_source_mutation_during_generation(case):
    case[3]['mutate']=True
    with pytest.raises(ValueError,match='manifest'):
        prepare(case)
    assert count(case)==0


@pytest.mark.parametrize('change',['receipt','manifest','candidate_bytes','baseline','path','digest_as_revision','scope'])
def test_submission_denies_mismatch(case,change):
    p=prepare(case)
    changes={}
    if change=='receipt':
        p['receipt']['model']='changed'
    elif change=='manifest':
        p['manifest'][case[2]['path']]='0'*64
    elif change=='candidate_bytes':
        (case[2]['destination']/p['receipt']['directory']/case[2]['path']).write_bytes(b'changed')
    elif change=='baseline':
        case[2]['baseline']['session']=str(uuid4())
    elif change=='path':
        p['receipt']['directory']='../outside'
        p['receipt_sha256']=flow._digest(p['receipt'])
    elif change=='digest_as_revision':
        changes['candidate_sha']=p['receipt']['candidate_manifest_sha256']
    else:
        case[1].allowed_paths=frozenset()
    with pytest.raises((ValueError,PermissionError)):
        submit(case,p,**changes)
    assert count(case)==0


def test_materialization_permission_required_before_inference(case):
    case[0].policy=Policy(allowed=frozenset({flow.ACTION,flow.ROUTE,flow.GENERATE}))
    with pytest.raises(PermissionError):
        prepare(case)
    assert not case[3]['calls'] and not list(case[2]['destination'].iterdir())


def test_revocation_between_preparation_and_submission(case):
    p=prepare(case)
    case[0].set_stopped(True)
    with pytest.raises(PermissionError):
        submit(case,p)
    assert count(case)==0
