from contextlib import contextmanager
from hashlib import sha256
from threading import RLock

import pytest
from nexus.knowledge_upload import Uploads, TTL


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.stopped = False
        self.denied = False
        self.policy = self

    def status(self):
        return {"stopped": self.stopped}

    def evaluate(self, action):
        return "deny" if self.denied else "allow"

    def require(self, action):
        if self.denied or self.stopped:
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
def setup(tmp_path):
    g = Guardian()
    clock = [0]
    u = Uploads(g, clock=lambda: clock[0], directory=tmp_path)
    yield u, g, clock
    u.close()


def begin(u, paged=False):
    data = b"abc"
    key = u.begin("txt", len(data), sha256(data).hexdigest(), paged=paged)["upload_id"]
    u.append(key, 0, data)
    return key


@pytest.mark.parametrize("reason", ["expired", "epoch", "denied", "stopped"])
def test_cleanup_closes_without_another_authorized_request(setup, reason):
    u, g, clock = setup
    key = begin(u)
    handle = u.sessions[key].file
    if reason == "expired":
        clock[0] = TTL
    elif reason == "epoch":
        g.epoch += 1
    elif reason == "denied":
        g.denied = True
    else:
        g.stopped = True
    u.cleanup()
    assert handle.closed and not u.sessions
    assert u.cancelled(key, 0)


def test_cleanup_keeps_live_upload(setup):
    u, _, clock = setup
    key = begin(u)
    clock[0] = TTL - 1
    u.cleanup()
    assert u.status(key)["complete"]


def test_discard_after_permission_revocation_is_idempotent(setup):
    u, g, _ = setup
    key = begin(u)
    handle = u.sessions[key].file
    g.denied = True
    assert u.discard(key) == {"discarded": True}
    assert u.discard(key) == {"discarded": True}
    assert handle.closed
    with pytest.raises(ValueError):
        u.discard("invalid")


def test_cleanup_during_paged_processing_cancels_publication(setup):
    u, _, clock = setup
    key = begin(u, paged=True)
    with u.complete_stream(key) as (_, stream, _, _, epoch):
        clock[0] = TTL
        u.cleanup()
        assert u.cancelled(key, epoch)
        assert stream.read(3) == b"abc"
    assert not u.processing


def test_private_mode_disables_temp_upload(tmp_path):
    u = Uploads(Guardian(), directory=tmp_path, enabled=False)
    try:
        with pytest.raises(PermissionError):
            begin(u)
        assert not u.sessions
        assert list(tmp_path.iterdir()) == []
    finally:
        u.close()
