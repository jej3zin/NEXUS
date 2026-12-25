from contextlib import closing
import sqlite3

import pytest
from nexus import knowledge_preference as p
from nexus import knowledge_lineage as k
from test_knowledge_lineage import Store, Guardian, ident


@pytest.fixture
def setup(tmp_path):
    store, g = Store(tmp_path/'db'), Guardian()
    with closing(store.connect()) as db, db:
        for sql in p.DDL:
            db.execute(sql)
    a,b,c = [store.add(i) for i in (1,2,3)]
    k.link(store,g,ident(1),ident(2),a,b,'review',confirmed=True)
    return store,g,[{'id':ident(i),'content_digest':d} for i,d in ((1,a),(2,b),(3,c))]


def choose(setup, choice, revision, confirmed=True):
    store,g,_ = setup
    return p.set_preference(store,g,ident(1),choice,revision,'reviewed',confirmed=confirmed)


def order(setup, candidates=None):
    store,_,items = setup
    with closing(store.connect()) as db:
        return [item['id'] for item in p.order_candidates(db,items if candidates is None else candidates)]


def test_preference_and_reversal(setup):
    assert order(setup)==[ident(1),ident(2),ident(3)]
    choose(setup,'replacement',0)
    assert order(setup)==[ident(2),ident(1),ident(3)]
    choose(setup,'previous',1)
    assert order(setup,[setup[2][1],setup[2][0],setup[2][2]])==[ident(1),ident(2),ident(3)]
    choose(setup,'neutral',2)
    assert order(setup)==[ident(1),ident(2),ident(3)]
    report=p.read(*setup[:2],ident(1),limit=2)
    assert report['current']['revision']==3
    assert [r['choice'] for r in report['events']]==['neutral','previous']
    assert p.read(*setup[:2],ident(1),before_revision=report['next_before_revision'])['events'][0]['choice']=='replacement'


def test_no_promotion_without_match_or_digest(setup):
    choose(setup,'replacement',0)
    a,b,c=setup[2]
    assert order(setup,[a,c])==[ident(1),ident(3)]
    assert order(setup,[a,dict(b,content_digest='stale'),c])==[ident(1),ident(2),ident(3)]


def test_stale_and_unchanged_rejected(setup):
    choose(setup,'replacement',0)
    for choice,revision in [('previous',0),('replacement',1)]:
        with pytest.raises(ValueError):
            choose(setup,choice,revision)
    assert p.read(*setup[:2],ident(1))['current']['revision']==1


def test_revocation_and_confirmation(setup):
    with pytest.raises(PermissionError):
        choose(setup,'replacement',0,False)
    setup[1].denied.add('learning.review')
    with pytest.raises(PermissionError):
        choose(setup,'replacement',0)
    setup[1].denied.clear(); setup[1].revoke=True
    with pytest.raises(PermissionError):
        choose(setup,'replacement',0)
    setup[1].revoke=False
    assert p.read(*setup[:2],ident(1))['current']['revision']==0


def test_rollback_preserves_originals(setup):
    store=setup[0]
    with closing(store.connect()) as db, db:
        before=db.execute('SELECT * FROM memories').fetchall()
        db.execute("CREATE TRIGGER fail AFTER INSERT ON knowledge_preference_events BEGIN SELECT RAISE(ABORT,'test'); END")
    with pytest.raises(sqlite3.IntegrityError):
        choose(setup,'replacement',0)
    with closing(store.connect()) as db:
        assert db.execute('SELECT * FROM memories').fetchall()==before
        assert db.execute('SELECT count(*) FROM knowledge_preference_events').fetchone()==(0,)


def test_stale_canonical_content_and_quota(setup,monkeypatch):
    monkeypatch.setattr(p,'MAX_EVENTS',0)
    with pytest.raises(ValueError,match='capacity'):
        choose(setup,'replacement',0)
    monkeypatch.setattr(p,'MAX_EVENTS',10)
    with closing(setup[0].connect()) as db, db:
        db.execute("UPDATE learning_proposals SET content='changed' WHERE id=?",(ident(2),))
    with pytest.raises(ValueError):
        choose(setup,'replacement',0)


@pytest.mark.parametrize('choice,revision',[('other',0),('replacement',True),('replacement',-1)])
def test_invalid_input(setup,choice,revision):
    with pytest.raises(ValueError):
        choose(setup,choice,revision)
