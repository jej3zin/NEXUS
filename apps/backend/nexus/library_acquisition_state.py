"""Pure acquisition lifecycle; no I/O, authorization, or job persistence."""
from enum import Enum


class State(str, Enum):
    QUEUED = "queued"
    TRANSFERRING = "transferring"
    VERIFYING = "verifying"
    PAUSED = "paused"
    INTERRUPTED = "interrupted"
    FAILED = "failed"
    CANCELLED = "cancelled"
    QUARANTINED = "quarantined"


class Event(str, Enum):
    START = "start"
    TRANSFER_FINISHED = "transfer_finished"
    PAUSE = "pause"
    INTERRUPT = "interrupt"
    REQUEUE = "requeue"
    FAIL = "fail"
    CANCEL = "cancel"
    QUARANTINE_CONFIRMED = "quarantine_confirmed"


_TRANSITIONS = {
    (State.QUEUED, Event.START): State.TRANSFERRING,
    (State.QUEUED, Event.PAUSE): State.PAUSED,
    (State.QUEUED, Event.CANCEL): State.CANCELLED,
    (State.TRANSFERRING, Event.TRANSFER_FINISHED): State.VERIFYING,
    (State.VERIFYING, Event.QUARANTINE_CONFIRMED): State.QUARANTINED,
    (State.PAUSED, Event.REQUEUE): State.QUEUED,
    (State.INTERRUPTED, Event.REQUEUE): State.QUEUED,
    (State.PAUSED, Event.CANCEL): State.CANCELLED,
    (State.INTERRUPTED, Event.CANCEL): State.CANCELLED,
}
for _active in (State.TRANSFERRING, State.VERIFYING):
    _TRANSITIONS[_active, Event.PAUSE] = State.PAUSED
    _TRANSITIONS[_active, Event.INTERRUPT] = State.INTERRUPTED
    _TRANSITIONS[_active, Event.FAIL] = State.FAILED
    _TRANSITIONS[_active, Event.CANCEL] = State.CANCELLED


def transition(state: State, event: Event) -> State:
    """Validate an edge only; the future Guardian workflow must prove events.

    QUARANTINE_CONFIRMED requires a durable receipt for exact stored bytes.
    Requeue never starts network I/O or carries authorization forward.
    """
    if not isinstance(state, State) or not isinstance(event, Event):
        raise ValueError("Invalid acquisition state or event")
    try:
        return _TRANSITIONS[state, event]
    except KeyError as exc:
        raise PermissionError("Acquisition transition denied") from exc
