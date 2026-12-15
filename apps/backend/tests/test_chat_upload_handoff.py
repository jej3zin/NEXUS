import asyncio
from uuid import uuid4

import pytest
from nexus.chat_upload import ChatUploads, MIB, TTL
from nexus.chat_upload_handoff import take, cleanup_loop, RawAttachment
from test_chat_upload import Guardian, spec


def bundle(tmp_path, kind="txt", data=b"hello"):
    g=Guardian();u=ChatUploads(g,directory=tmp_path);key=str(uuid4())
    u.begin(key,[spec(kind,data)]);u.append(key,0,0,data)
    return u,g,key


def test_raw_handoff_and_replay(tmp_path):
    u,g,key=bundle(tmp_path)
    calls=[]
    try:
        assert take(u,key,lambda n,c:calls.append((n,c)),lambda:False)==(0,[RawAttachment("txt",b"hello")],2*MIB)
        assert calls==[(8,0)]
        with pytest.raises(ValueError):take(u,key,lambda *_:None,lambda:False)
    finally:u.close()


def test_image_preflight_before_consumption(tmp_path):
    u,g,key=bundle(tmp_path,"png",b"abc")
    def insufficient(n,c):
        assert (n,c)==(4,1)
        raise RuntimeError("memory")
    try:
        with pytest.raises(RuntimeError):take(u,key,insufficient,lambda:False)
        assert u.status(key)["complete"]
        assert take(u,key,lambda *_:None,lambda:False)[2]==8*MIB
    finally:u.close()


def test_cancellation_before_and_after_preflight(tmp_path):
    u,g,key=bundle(tmp_path)
    try:
        with pytest.raises(InterruptedError):take(u,key,lambda *_:None,lambda:True)
        checks=iter([False,True])
        with pytest.raises(InterruptedError):take(u,key,lambda *_:None,lambda:next(checks))
        assert u.status(key)["complete"]
    finally:u.close()


def test_revoked_epoch_during_preflight(tmp_path):
    u,g,key=bundle(tmp_path)
    def revoke(*_):g.epoch+=1
    try:
        with pytest.raises(PermissionError):take(u,key,revoke,lambda:False)
        u.cleanup();assert key not in u.bundles
    finally:u.close()


def test_incomplete_and_private(tmp_path):
    g=Guardian();key=str(uuid4());u=ChatUploads(g,directory=tmp_path)
    try:
        u.begin(key,[spec("txt",b"abc")])
        with pytest.raises(ValueError):take(u,key,lambda *_:None,lambda:False)
        assert not u.status(key)["complete"]
    finally:u.close()
    u=ChatUploads(g,directory=tmp_path,enabled=False)
    try:
        with pytest.raises(PermissionError):u.begin(key,[spec("txt",b"abc")])
        with pytest.raises(PermissionError):u.status(key)
        assert u.discard(key)=={"discarded":True}
    finally:u.close()


def test_periodic_cleanup(tmp_path):
    g=Guardian();clock=[0];u=ChatUploads(g,directory=tmp_path,clock=lambda:clock[0]);key=str(uuid4())
    u.begin(key,[spec("txt",b"abc")]);h=u.bundles[key].handles[0];clock[0]=TTL
    async def run():
        task=asyncio.create_task(cleanup_loop(u,interval=0.001))
        try:
            for _ in range(100):
                if h.closed:break
                await asyncio.sleep(0.002)
            assert h.closed and key not in u.bundles
        finally:
            task.cancel();await asyncio.gather(task,return_exceptions=True)
    try:asyncio.run(run())
    finally:u.close()



def test_nonreentrant_publication_contract(tmp_path):
    from contextlib import contextmanager
    from threading import Lock

    class StrictGuardian(Guardian):
        def __init__(self):
            super().__init__()
            self.control = Lock()

        @contextmanager
        def authorized_publication(self, epoch, actions):
            with self.lock:
                # RuntimeGuardian uses a non-reentrant control lock. Fail
                # immediately rather than hanging the test on nested acquisition.
                assert self.control.acquire(blocking=False), "nested publication lease"
                try:
                    with super().authorized_publication(epoch, actions):
                        yield
                finally:
                    self.control.release()

    g = StrictGuardian()
    u = ChatUploads(g, directory=tmp_path)
    key = str(uuid4())
    try:
        u.begin(key, [spec("txt", b"hello")])
        u.append(key, 0, 0, b"hello")
        assert take(u, key, lambda *_: None, lambda: False) == (0, [RawAttachment("txt", b"hello")], 2*MIB)
        assert not u.bundles
    finally:
        u.close()


def test_consume_rejects_wrong_epoch_without_reading(tmp_path):
    u, g, key = bundle(tmp_path)
    try:
        with pytest.raises(PermissionError):
            u.consume(key, expected_epoch=1)
        assert u.status(key)["complete"]
        assert u.consume(key, expected_epoch=g.epoch)[1] == [("txt", b"hello")]
    finally:
        u.close()
