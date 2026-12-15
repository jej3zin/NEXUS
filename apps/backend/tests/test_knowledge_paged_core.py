from contextlib import contextmanager, closing
from hashlib import sha256
import sqlite3
from threading import RLock
import pytest
from nexus import knowledge_upload as u, knowledge_paged as p, knowledge_stage as s, knowledge_batch_review as r

class Guardian:
    def __init__(self):
        self.lock=RLock();self.epoch=0;self.denied=set();self.policy=self
    def evaluate(self,a):return 'deny' if a in self.denied else 'allow'
    def require(self,a):
        if a in self.denied:raise PermissionError(a)
    @contextmanager
    def authorized_publication(self,epoch,actions):
        with self.lock:
            if epoch!=self.epoch:raise PermissionError('revoked')
            for a in actions:self.require(a)
            yield
class Store:
    def __init__(self,path):
        self.path=path
        with closing(self.connect()) as db,db:
            db.executescript('CREATE TABLE learning_proposals(id TEXT PRIMARY KEY,kind TEXT,content TEXT,source TEXT,confidence REAL,state TEXT,created_at TEXT,reviewed_at TEXT,review_note TEXT);CREATE TABLE memories(id TEXT PRIMARY KEY,content TEXT,source TEXT,created_at TEXT);')
    def connect(self):return sqlite3.connect(self.path)
    def counts(self):
        with closing(self.connect()) as db:return tuple(db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('learning_proposals','memories'))
@pytest.fixture
def setup(tmp_path):
    g=Guardian();up=u.Uploads(g,directory=tmp_path);st=Store(tmp_path/'db')
    yield up,st,g
    up.close()

def upload(up,data,paged=True,kind='jsonl'):
    key=up.begin(kind,len(data),sha256(data).hexdigest(),paged=paged)['upload_id']
    for start in range(0,len(data),u.CHUNK_BYTES):up.append(key,start,data[start:start+u.CHUNK_BYTES])
    return key

def test_roundtrip(setup):
    up,st,g=setup; data=b'\n'.join(b'{"id":%d}'%i for i in range(105));key=upload(up,data)
    for page,count in [(0,100),(1,5)]:
        pre=p.preview(up,key,page);assert pre['count']==count and pre['total_records']==105
        assert pre['source'].endswith(f':p{page:02d}') and sha256(data).hexdigest() in pre['source']
        result=p.stage(st,up,key,page,pre['digest'],confirmed=True);assert result['created']==count
        assert p.stage(st,up,key,page,pre['digest'],confirmed=True)['skipped']==count
        batch=r.review_preview(st,g,result['source']);assert batch['count']==count
        assert r.approve_batch(st,g,batch['source'],batch['digest'],'reviewed',confirmed=True)['approved']==count
    assert st.counts()==(105,105)

def test_auth_digest_and_rollback(setup):
    up,st,g=setup;key=upload(up,b'{"id":1}\n{"id":2}');pre=p.preview(up,key,0)
    with pytest.raises(PermissionError):p.stage(st,up,key,0,pre['digest'],confirmed=False)
    with pytest.raises(ValueError):p.stage(st,up,key,0,'a'*64,confirmed=True)
    g.denied.add('learning.write')
    with pytest.raises(PermissionError):p.stage(st,up,key,0,pre['digest'],confirmed=True)
    g.denied.clear()
    with closing(st.connect()) as db,db:db.execute("CREATE TRIGGER fail BEFORE INSERT ON learning_proposals WHEN NEW.content = '{\"id\":2}' BEGIN SELECT RAISE(ABORT,'test'); END")
    with pytest.raises(sqlite3.IntegrityError):p.stage(st,up,key,0,pre['digest'],confirmed=True)
    assert st.counts()==(0,0)

def test_large_and_legacy_limits(setup):
    up,st,g=setup;data=(b'{"text":"'+b'x'*10000+b'"}\n')*900
    assert len(data)>u.MAX_BYTES
    with pytest.raises(ValueError):upload(up,data,paged=False)
    with pytest.raises(ValueError):upload(up,b'x',kind='sqlite')
    key=upload(up,data);assert p.preview(up,key,8)['total_records']==900
    with pytest.raises(ValueError):
        with up.complete(key):pass
    assert st.counts()==(0,0)

def test_discard_during_scan(setup,monkeypatch):
    up,st,g=setup;key=upload(up,b'{"id":1}');original=p.knowledge_stream.scan_page
    def discard(*args,**kwargs):
        up.discard(key);return original(*args,**kwargs)
    monkeypatch.setattr(p.knowledge_stream,'scan_page',discard)
    with pytest.raises(s.ImportCancelled):p.preview(up,key,0)
    assert not up.processing and st.counts()==(0,0)

def test_epoch_during_scan(setup,monkeypatch):
    up,st,g=setup;key=upload(up,b'{"id":1}');original=p.knowledge_stream.scan_page
    def revoke(*args,**kwargs):g.epoch+=1;return original(*args,**kwargs)
    monkeypatch.setattr(p.knowledge_stream,'scan_page',revoke)
    with pytest.raises(PermissionError):p.preview(up,key,0)
    assert st.counts()==(0,0)

def test_legacy_descriptor_compatibility(setup):
    up,st,g=setup;key=upload(up,b'{"id":1}',paged=False)
    with up.complete(key) as (kind,data,epoch):assert data==b'{"id":1}'
    with pytest.raises(ValueError):p.preview(up,key,0)

def test_source_boundary():
    h='a'*64
    for kind in ('txt','jsonl'):
        for page in ('00','99'):r.validate_source(f'knowledge-import:v1:{kind}:{h}:p{page}')
    r.validate_source(f'knowledge-import:v1:sqlite:{h}')
    for source in (f'knowledge-import:v1:sqlite:{h}:p00',f'knowledge-import:v1:jsonl:{h}:p100',f'knowledge-import:v1:jsonl:{h}:p-1'):
        with pytest.raises(ValueError):r.validate_source(source)
