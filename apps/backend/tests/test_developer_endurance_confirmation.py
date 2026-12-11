"""Local socket framing/identity tests; no service or inference launched."""
import os
import socket

import pytest

from nexus.developer_endurance import EndurancePlan
from nexus import developer_endurance_confirmation as confirmation

RUN = "d"*32
PLAN = EndurancePlan("a"*40, "b"*64, "c"*64, "8h")
DOC = confirmation.review_document(PLAN, RUN)


@pytest.mark.parametrize("approved", [True, False, 1, None])
def test_exact_one_shot_review(approved):
    left, right = socket.socketpair()
    with left, right:
        left.settimeout(1)
        left.sendall(confirmation.frame(DOC)+b"\n")
        seen = []
        result = confirmation.review_from_supervisor(
            right, DOC, os.getpid(), confirm=lambda doc: seen.append(doc) or approved)
        assert result is (approved is True)
        assert seen == [DOC]
        assert confirmation.read_frame(left) == confirmation.response(confirmation.frame(DOC), approved)


@pytest.mark.parametrize("changed", ["run_id", "release_digest", "mode", "scope", "integration_allowed", "sleep_inhibition"])
def test_changed_review_never_prompts(changed):
    left, right = socket.socketpair()
    with left, right:
        altered = {**DOC, changed: "invalid"}
        left.sendall(confirmation.frame(altered)+b"\n")
        with pytest.raises(PermissionError, match="exact plan"):
            confirmation.review_from_supervisor(
                right, DOC, os.getpid(), confirm=lambda _: pytest.fail("Unexpected prompt"))


def test_wrong_peer_never_prompts():
    left, right = socket.socketpair()
    with left, right:
        with pytest.raises(PermissionError, match="peer mismatch"):
            confirmation.review_from_supervisor(
                right, DOC, os.getpid()+1, confirm=lambda _: pytest.fail("Unexpected prompt"))


@pytest.mark.parametrize("raw", [b"abc\nextra", b"a"*4096])
def test_invalid_frames(raw):
    left, right = socket.socketpair()
    with left, right:
        right.settimeout(1)
        left.sendall(raw)
        with pytest.raises(ValueError):
            confirmation.read_frame(right)


def test_closed_channel_never_grants():
    left, right = socket.socketpair()
    left.close()
    with right, pytest.raises(PermissionError):
        confirmation.read_frame(right)


def test_exact_response_is_scope_bound():
    raw = confirmation.frame(DOC)
    other = confirmation.frame({**DOC, "run_id": "e"*32})
    assert confirmation.response(raw, True) != confirmation.response(other, True)
    assert confirmation.response(raw, 1) == b"DECLINE"
