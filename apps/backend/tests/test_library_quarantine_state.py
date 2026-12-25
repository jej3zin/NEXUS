import pytest
from nexus.library_quarantine_state import State, Event, transition

ALLOWED = {
    (State.PENDING, Event.START_SCAN): State.SCANNING,
    (State.INCONCLUSIVE, Event.START_SCAN): State.SCANNING,
    (State.SUSPICIOUS, Event.START_SCAN): State.SCANNING,
    (State.DETECTED, Event.START_SCAN): State.SCANNING,
    (State.CLEAN, Event.START_SCAN): State.SCANNING,
    (State.SCANNING, Event.SCAN_ERROR): State.INCONCLUSIVE,
    (State.SCANNING, Event.SCAN_SUSPICIOUS): State.SUSPICIOUS,
    (State.SCANNING, Event.SCAN_DETECTED): State.DETECTED,
    (State.SCANNING, Event.SCAN_CLEAN): State.CLEAN,
    (State.CLEAN, Event.APPROVE_REVIEW): State.REVIEWED,
    (State.REVIEWED, Event.RELEASE): State.RELEASED,
}

@pytest.mark.parametrize("state", list(State))
@pytest.mark.parametrize("event", list(Event))
def test_matrix(state, event):
    if event is Event.INVALIDATE:
        assert transition(state,event) is State.INCONCLUSIVE
    elif (state,event) in ALLOWED:
        assert transition(state,event) is ALLOWED[state,event]
    else:
        with pytest.raises(PermissionError):
            transition(state,event)

@pytest.mark.parametrize("state,event", [
    ("pending",Event.START_SCAN),
    (State.PENDING,"start_scan"),
    (None,Event.RELEASE),
    (State.REVIEWED,None),
])
def test_invalid_types(state,event):
    with pytest.raises(ValueError):
        transition(state,event)

def test_full_review_flow():
    state=State.PENDING
    for event in (Event.START_SCAN,Event.SCAN_CLEAN,Event.APPROVE_REVIEW,Event.RELEASE):
        state=transition(state,event)
    assert state is State.RELEASED
    assert transition(state,Event.INVALIDATE) is State.INCONCLUSIVE
