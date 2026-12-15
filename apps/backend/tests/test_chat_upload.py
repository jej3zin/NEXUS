from contextlib import contextmanager
from hashlib import sha256
import os
import stat
from threading import RLock
from uuid import uuid4

import pytest
from nexus.chat_upload import ChatUploads, declaration, MIB, TTL


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.denied = set()
        self.stopped = False
        self.policy = self

    def status(self):
        return {"stopped": self.stopped}

    def evaluate(self, action):
        return "deny" if action in self.denied else "allow"

    def require(self, action):
        if self.stopped or action in self.denied:
            raise PermissionError(action)

    @contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            if epoch != self.epoch:
                raise PermissionError("revoked")
            for action in actions:
                self.require(action)
            yield


def spec(kind, data):
    return {"kind":kind,"size":len(data),"digest":sha256(data).hexdigest()}


@pytest.fixture
def setup(tmp_path):
    g, clock = Guardian(), [0]
    u = ChatUploads(g, directory=tmp_path, clock=lambda: clock[0])
    yield u,g,clock,tmp_path
    u.close()


def test_transfer_replay_and_one_use(setup):
    u,g,_,path=setup
    key=str(uuid4()); files=[spec("png",b"abcdef"),spec("jpeg",b"xyz")]
    receipt=u.begin(key,files)
    assert u.begin(key,files)==receipt
    assert not receipt["complete"]
    handles=u.bundles[key].handles
    for h in handles:
        info=os.fstat(h.fileno()); assert stat.S_IMODE(info.st_mode)==0o600 and info.st_nlink==0
    assert list(path.iterdir())==[]
    u.append(key,0,0,b"abc")
    assert u.append(key,0,0,b"abc")["files"][0]["received"]==3
    with pytest.raises(ValueError):u.append(key,0,0,b"bad")
    with pytest.raises(ValueError):u.append(key,0,4,b"ef")
    with pytest.raises(ValueError):u.consume(key)
    u.append(key,0,3,b"def"); assert u.append(key,1,0,b"xyz")["complete"]
    assert u.consume(key)==(0,[("png",b"abcdef"),("jpeg",b"xyz")])
    assert all(h.closed for h in handles)
    with pytest.raises(ValueError):u.consume(key)


def test_large_real_transfer(setup):
    u,_,_,_=setup;key=str(uuid4());data=b"x"*(3*MIB)
    u.begin(key,[spec("png",data)])
    for offset in range(0,len(data),256*1024):u.append(key,0,offset,data[offset:offset+256*1024])
    assert u.consume(key)[1]==[("png",data)]


def test_digest_mismatch_drops_entire_bundle(setup):
    u,_,_,_=setup;key=str(uuid4());u.begin(key,[spec("txt",b"abc")]);handle=u.bundles[key].handles[0]
    u.append(key,0,0,b"abd")
    with pytest.raises(ValueError,match="digest"):u.consume(key)
    assert handle.closed and key not in u.bundles


def test_policy_and_epoch_cleanup(setup):
    u,g,_,_=setup;key=str(uuid4());files=[spec("mp4",b"a")]
    for action in ("chat.generate","vision.analyze","documents.read"):
        g.denied.add(action)
        with pytest.raises(PermissionError):u.begin(key,files)
        g.denied.clear()
    u.begin(key,files);handle=u.bundles[key].handles[0];g.denied.add("vision.analyze");u.cleanup();assert handle.closed
    g.denied.clear();u.begin(key,files);handle=u.bundles[key].handles[0];g.epoch+=1;u.cleanup();assert handle.closed
    u.begin(key,files);handle=u.bundles[key].handles[0];g.stopped=True;u.cleanup();assert handle.closed


def test_expiry_and_discard(setup):
    u,g,clock,_=setup;key=str(uuid4());u.begin(key,[spec("txt",b"a")]);handle=u.bundles[key].handles[0]
    clock[0]+=TTL;u.cleanup();assert handle.closed
    u.begin(key,[spec("txt",b"a")]);handle=u.bundles[key].handles[0];g.denied.add("documents.read")
    assert u.discard(key)=={"discarded":True} and handle.closed


def test_reserved_capacity(setup):
    u,_,_,_=setup;files=[{"kind":"png","size":8*MIB,"digest":"a"*64}]
    keys=[str(uuid4()) for _ in range(3)]
    u.begin(keys[0],files);u.begin(keys[1],files)
    with pytest.raises(ValueError,match="capacity"):u.begin(keys[2],files)
    u.discard(keys[0]);u.begin(keys[2],files)
    with pytest.raises(ValueError,match="Conflicting"):u.begin(keys[2],[spec("txt",b"a")])


def test_short_write_discards_bundle(setup,monkeypatch):
    u,_,_,_=setup;key=str(uuid4());u.begin(key,[spec("txt",b"abc")]);handle=u.bundles[key].handles[0];write=handle.write
    monkeypatch.setattr(handle,"write",lambda data:write(data[:1]))
    with pytest.raises(OSError):u.append(key,0,0,b"abc")
    assert handle.closed and key not in u.bundles


@pytest.mark.parametrize("files", [[], [{"kind":"png","size":True,"digest":"a"*64}],
    [{"kind":"pdf","size":2*MIB+1,"digest":"a"*64}], [spec("wav",b"a"),spec("mp4",b"b")],
    [spec("txt",b"a")]*5, [{"kind":"png","size":3*MIB,"digest":"a"*64},spec("txt",b"a")]])
def test_invalid_declaration(files):
    with pytest.raises(ValueError):declaration(files)
