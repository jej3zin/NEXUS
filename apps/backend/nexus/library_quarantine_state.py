"""Pure quarantine state rules; not authorization or persistence."""
from enum import Enum

class State(str, Enum):
    PENDING = "pending"
    SCANNING = "scanning"
    INCONCLUSIVE = "inconclusive"
    SUSPICIOUS = "suspicious"
    DETECTED = "detected"
    CLEAN = "clean"
    REVIEWED = "reviewed"
    RELEASED = "released"

class Event(str, Enum):
    START_SCAN = "start_scan"
    SCAN_ERROR = "scan_error"
    SCAN_SUSPICIOUS = "scan_suspicious"
    SCAN_DETECTED = "scan_detected"
    SCAN_CLEAN = "scan_clean"
    APPROVE_REVIEW = "approve_review"
    RELEASE = "release"
    INVALIDATE = "invalidate"

_TRANSITIONS = {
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

def transition(state: State, event: Event) -> State:
    if not isinstance(state, State) or not isinstance(event, Event):
        raise ValueError("Invalid quarantine state or event")
    if event is Event.INVALIDATE:
        return State.INCONCLUSIVE
    try:
        return _TRANSITIONS[state, event]
    except KeyError as exc:
        raise PermissionError("Quarantine transition denied") from exc
