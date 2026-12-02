import json
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nexus import selfdev_recovery_import as importer
from nexus.guardian import Policy, RuntimeGuardian
from nexus.learning import LearningStore
from nexus.learning_api import router
from nexus.selfdev_correction import _digest
from test_selfdev_recovery_records import archive, case, save


@pytest.fixture
def imported(archive, tmp_path):
    result = save(archive)
    record = {k:result[k] for k in ('draft','record_sha256')}
    path = tmp_path/'application.db'
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        'learning.write','learning.read','learning.review','memory.read','memory.write','guardian.stop','guardian.resume'})))
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE agent_availability (kind TEXT, name TEXT, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), PRIMARY KEY(kind,name))')
        db.execute('CREATE TABLE learning_proposals (id TEXT PRIMARY KEY, kind TEXT NOT NULL, content TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL, reviewed_at TEXT, review_note TEXT)')
        db.execute('CREATE TABLE memories (id TEXT PRIMARY KEY, content TEXT NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL)')
        db.execute('CREATE TABLE schema_version (version INTEGER PRIMARY KEY)')
        db.execute('INSERT INTO schema_version VALUES (6)')
    store = LearningStore(path)
    source = record['draft']['proposal']['source'].split(':')
    args = dict(data=json.dumps(record).encode(), expected_record_sha256=record['record_sha256'],
                proposal_id=source[2],candidate_session=source[3],confirmed=True)
    return path, guardian, store, args, record


def call(case, **changes):
    args = dict(case[3], **changes)
    return importer.import_recovery(case[0], case[1], **args)


def counts(case):
    with sqlite3.connect(case[0]) as db:
        return tuple(db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                     for table in ('learning_proposals','memories'))


def test_import_pending_and_explicit_review(imported):
    first = call(imported)
    assert first['created'] and not first['memory_written']
    assert first['proposal']['state']=='pending' and counts(imported)==(1,0)
    assert imported[3]['expected_record_sha256'] in first['proposal']['content']
    assert call(imported)==dict(first,created=False)
    identifier=first['proposal']['id']
    assert imported[2].review(identifier,'approved','Reviewed')['state']=='approved'
    assert counts(imported)==(1,1)
    assert call(imported)['proposal']['state']=='approved' and counts(imported)==(1,1)


def test_rejected_draft_not_reopened(imported):
    item=call(imported)['proposal']['id']
    imported[2].review(item,'rejected','Not established')
    assert call(imported)['proposal']['state']=='rejected' and counts(imported)==(1,0)


@pytest.mark.parametrize('change', ['confirmation','digest','session','tamper','duplicate_json','too_large'])
def test_invalid_transfer_denied(imported,change):
    args=dict(imported[3])
    if change=='confirmation': args['confirmed']=False
    elif change=='digest': args['expected_record_sha256']='0'*64
    elif change=='session': args['candidate_session']=str(uuid4())
    elif change=='tamper': args['data']=args['data'].replace(b'"experience"',b'"correction"')
    elif change=='duplicate_json': args['data']=b'{"draft":null,'+args['data'][1:]
    else: args['data']=b'x'*16385
    with pytest.raises((PermissionError,ValueError)): call(imported,**args)
    assert counts(imported)==(0,0)


def test_changed_archive_with_same_source_conflicts(imported):
    call(imported)
    record=imported[4]
    record['draft']['comparison_sha256']='f'*64
    record['record_sha256']=_digest(record['draft'])
    with pytest.raises(ValueError,match='Conflicting'):
        call(imported,data=json.dumps(record).encode(),expected_record_sha256=record['record_sha256'])
    assert counts(imported)==(1,0)


def test_reserved_source_denied_in_generic_learning_store(imported):
    with pytest.raises(ValueError,match='Reserved'):
        imported[2].propose(**imported[4]['draft']['proposal'])
    assert counts(imported)==(0,0)


@pytest.mark.parametrize('kind,name',[('area','coding'),('agent','developer')])
def test_disabled_agent_blocks_import(imported,kind,name):
    with sqlite3.connect(imported[0]) as db:
        db.execute('INSERT INTO agent_availability VALUES (?,?,0)',(kind,name))
    with pytest.raises(PermissionError): call(imported)
    assert counts(imported)==(0,0)


def test_cross_process_stop_blocks_import(imported):
    other = RuntimeGuardian(imported[0], Policy(allowed=frozenset({'guardian.stop'})))
    other.set_stopped(True)
    assert not imported[1].status()['stopped']
    with pytest.raises(PermissionError): call(imported)
    assert counts(imported)==(0,0)


def test_cancel_rolls_back_insert(imported):
    checks=[]
    def cancelled():
        checks.append(1)
        return len(checks)>1
    with pytest.raises(PermissionError): call(imported,cancelled=cancelled)
    assert counts(imported)==(0,0)


def test_queue_limit(imported,monkeypatch):
    monkeypatch.setattr(importer,'MAX_PENDING',0)
    with pytest.raises(ValueError,match='capacity'): call(imported)
    assert counts(imported)==(0,0)


def test_application_learning_route(imported):
    app=FastAPI()
    app.state.db, app.state.learning=imported[0],imported[2]
    app.state.core=SimpleNamespace(guardian=imported[1])
    app.include_router(router)
    client=TestClient(app)
    body={k:v for k,v in imported[3].items() if k!='data'}
    body['record']=imported[3]['data'].decode()
    url='/api/v1/learning/proposals/import-recovery'
    assert client.post(url,json=dict(body,confirmed=False)).status_code==403
    assert client.post(url,json=dict(body,confirmed='true')).status_code==422
    assert client.post(url,json=dict(body,extra='denied')).status_code==422
    response=client.post(url,json=body)
    assert response.status_code==200,response.text
    assert response.json()['created'] and counts(imported)==(1,0)
    item=response.json()['proposal']['id']
    assert client.post('/api/v1/learning/proposals/'+item+'/review',json={'decision':'approved','note':'Review completed'}).status_code==200
    assert counts(imported)==(1,1)
