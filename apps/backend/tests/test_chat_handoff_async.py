"""Exercise real spool files and cancellation at the preparation boundary."""
import asyncio
from contextlib import contextmanager
from hashlib import sha256
from threading import Event, Lock, RLock, Thread, get_ident
from uuid import uuid4

import pytest
from nexus import chat_upload_handoff as handoff
from nexus.chat_upload import ChatUploads


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.control = Lock()
        self.epoch = 0
        self.policy = self

    def status(self):
        return {"stopped": False}

    def evaluate(self, action):
        return "allow"

    def require(self, action):
        pass

    @contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            assert self.control.acquire(blocking=False), "nested publication"
            try:
                if self.epoch != epoch:
                    raise PermissionError("revoked")
                yield
            finally:
                self.control.release()


def fill(uploads, key, data=b"local"):
    uploads.begin(key, [{"kind": "txt", "size": len(data), "digest": sha256(data).hexdigest()}])
    uploads.append(key, 0, 0, data)


@pytest.fixture
def bundle(tmp_path):
    g = Guardian()
    u = ChatUploads(g, directory=tmp_path)
    key = str(uuid4())
    fill(u, key)
    try:
        yield u, g, key
    finally:
        u.close()


def test_preflight_does_not_hold_guardian_lock(bundle):
    u, g, key = bundle
    def preflight(*_):
        checked = Event()
        def probe():
            with g.lock, u.lock:
                checked.set()
        thread = Thread(target=probe, daemon=True)
        thread.start()
        assert checked.wait(0.5), "preflight holds authorization locks"
        thread.join()
    assert handoff.take(u, key, preflight, lambda: False)[1] == [handoff.RawAttachment("txt", b"local")]


def test_replacement_same_id_and_digest_is_rejected(bundle):
    u, _, key = bundle
    original = u.bundles[key].handles[0]
    def replace(*_):
        u.discard(key)
        fill(u, key)
    with pytest.raises(ValueError, match="changed"):
        handoff.take(u, key, replace, lambda: False)
    assert original.closed and u.status(key)["complete"]


def test_revocation_during_preflight_is_rejected(bundle):
    u, g, key = bundle
    def revoke(*_):
        g.epoch += 1
    with pytest.raises(PermissionError):
        handoff.take(u, key, revoke, lambda: False)
    u.cleanup()
    assert not u.bundles


def test_async_preparation_uses_worker(bundle):
    u, _, key = bundle
    async def run():
        loop_thread = get_ident()
        def preflight(*_):
            assert get_ident() != loop_thread
        return await handoff.take_async(u, key, preflight, Event())
    assert asyncio.run(run())[1] == [handoff.RawAttachment("txt", b"local")]
    assert not u.bundles


def test_async_cancellation_joins_worker_without_consuming(bundle):
    u, _, key = bundle
    entered, release, finished, canceled = Event(), Event(), Event(), Event()
    def preflight(*_):
        entered.set()
        try:
            assert release.wait(2)
        finally:
            finished.set()
    async def run():
        task = asyncio.create_task(handoff.take_async(u, key, preflight, canceled))
        try:
            async with asyncio.timeout(3):
                while not entered.is_set():
                    if task.done():
                        task.result()
                    await asyncio.sleep(0.001)
                task.cancel()
                await asyncio.sleep(0.01)
                assert canceled.is_set() and not task.done()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert finished.is_set()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
    asyncio.run(run())
    assert u.status(key)["complete"]


def test_user_cancellation_during_preflight(bundle):
    u, _, key = bundle
    canceled = Event()
    def preflight(*_):
        canceled.set()
    with pytest.raises(InterruptedError):
        asyncio.run(handoff.take_async(u, key, preflight, canceled))
    assert u.status(key)["complete"]
