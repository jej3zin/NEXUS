from contextlib import contextmanager
from hashlib import sha256
from threading import RLock

import pytest
from nexus import knowledge_upload as k


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.denied = False

    def require(self, action):
        if self.denied:
            raise PermissionError(action)

    @contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            if epoch != self.epoch:
                raise PermissionError("revoked")
            for action in actions:
                self.require(action)
            yield


@pytest.fixture
def setup():
    g = Guardian()
    clock = [0]
    uploads = k.Uploads(g, clock=lambda: clock[0])
    yield uploads, g, clock
    uploads.close()


def begin(uploads, data=b"abcdef", digest=None):
    return uploads.begin("jsonl", len(data), digest or sha256(data).hexdigest())["upload_id"]


def test_resume_and_retry(setup):
    u,g,_ = setup
    key = begin(u)
    assert u.append(key,0,b"abc")["received"] == 3
    assert u.status(key)["received"] == 3
    assert u.append(key,0,b"abc")["received"] == 3
    assert u.append(key,3,b"def")["complete"]
    with u.complete(key) as (kind,data,epoch):
        assert (kind,data,epoch)==("jsonl",b"abcdef",g.epoch)
        assert not u.cancelled(key,epoch)
    assert u.status(key)["complete"]


@pytest.mark.parametrize("offset,data", [(1,b"x"),(4,b"x"),(3,b"defg"),(2,b"cd"),(0,b"wrong"),(True,b"x"),(3,b"")])
def test_invalid_chunks_do_not_mutate(setup,offset,data):
    u,_,_=setup
    key=begin(u);u.append(key,0,b"abc")
    with pytest.raises(ValueError):
        u.append(key,offset,data)
    assert u.status(key)["received"]==3


def test_incomplete_and_digest_failure(setup):
    u,_,_=setup
    key=begin(u,digest="a"*64)
    with pytest.raises(ValueError):
        with u.complete(key): pass
    u.append(key,0,b"abcdef")
    with pytest.raises(ValueError,match="digest"):
        with u.complete(key): pass
    with pytest.raises(ValueError): u.status(key)


def test_quota_and_expiry(setup):
    u,_,clock=setup
    a,b=begin(u),begin(u)
    with pytest.raises(ValueError,match="capacity"): begin(u)
    clock[0]=k.TTL-1;u.append(a,0,b"a")
    clock[0]=k.TTL
    with pytest.raises(ValueError): u.status(b)
    assert u.status(a)["received"]==1
    begin(u)


def test_revocation_and_restart(setup):
    u,g,_=setup
    key=begin(u);u.append(key,0,b"abc")
    g.denied=True
    with pytest.raises(PermissionError): u.status(key)
    g.denied=False;g.epoch+=1
    with pytest.raises(ValueError): u.status(key)
    assert u.cancelled(key,0)
    key=begin(u)
    with pytest.raises(ValueError): k.Uploads(g).status(key)


def test_discard_processing_and_close(setup):
    u,g,_=setup
    key=begin(u);u.append(key,0,b"abcdef")
    other=begin(u);u.append(other,0,b"abcdef")
    with u.complete(key) as (_,data,epoch):
        with pytest.raises(ValueError):
            with u.complete(other): pass
        assert u.discard(key)=={"discarded":True}
        assert u.cancelled(key,epoch)
        assert data==b"abcdef"
    with u.complete(other): pass
    u.close()
    assert not u.sessions
    with pytest.raises(RuntimeError): begin(u)


@pytest.mark.parametrize("kind,size,digest", [("png",1,"a"*64),("txt",0,"a"*64),("txt",k.MAX_BYTES+1,"a"*64),("txt",True,"a"*64),("txt",1,"bad")])
def test_declaration_limits(setup,kind,size,digest):
    u,_,_=setup
    with pytest.raises(ValueError): u.begin(kind,size,digest)
    assert not u.sessions


def test_chunk_limit(setup):
    u,_,_=setup
    key=begin(u,b"a"*(k.CHUNK_BYTES+1))
    with pytest.raises(ValueError):u.append(key,0,b"a"*(k.CHUNK_BYTES+1))
    assert u.status(key)["received"]==0
