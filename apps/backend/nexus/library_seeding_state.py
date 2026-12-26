"""Pure seeding/reseeding lifecycle; no I/O, permission grant or worker launch."""
from enum import Enum


class State(str, Enum):
    PROPOSED = "proposed"
    VERIFYING = "verifying"
    VERIFIED = "verified"
    SEEDING = "seeding"
    PAUSED = "paused"
    INTERRUPTED = "interrupted"
    BLOCKED = "blocked"
    FINISHED = "finished"
    CANCELLED = "cancelled"


class Event(str, Enum):
    VERIFY = "verify"
    VERIFIED = "verified"
    START_AUTHORIZED = "start_authorized"
    PAUSE = "pause"
    INTERRUPT = "interrupt"
    BLOCK = "block"
    FINISH = "finish"
    CANCEL = "cancel"


_TRANSITIONS = {
    (State.PROPOSED, Event.VERIFY): State.VERIFYING,
    (State.PAUSED, Event.VERIFY): State.VERIFYING,
    (State.INTERRUPTED, Event.VERIFY): State.VERIFYING,
    (State.VERIFYING, Event.VERIFIED): State.VERIFIED,
    (State.VERIFIED, Event.START_AUTHORIZED): State.SEEDING,
    (State.SEEDING, Event.FINISH): State.FINISHED,
}

for _state in (State.PROPOSED, State.VERIFYING, State.VERIFIED, State.SEEDING):
    _TRANSITIONS[_state, Event.PAUSE] = State.PAUSED
    _TRANSITIONS[_state, Event.BLOCK] = State.BLOCKED
    _TRANSITIONS[_state, Event.CANCEL] = State.CANCELLED

for _state in (State.VERIFYING, State.VERIFIED, State.SEEDING):
    _TRANSITIONS[_state, Event.INTERRUPT] = State.INTERRUPTED

for _state in (State.PAUSED, State.INTERRUPTED):
    _TRANSITIONS[_state, Event.BLOCK] = State.BLOCKED
    _TRANSITIONS[_state, Event.CANCEL] = State.CANCELLED


def transition(state: State, event: Event) -> State:
    """Validate an edge only. Neither enum values nor states are credentials.

    VERIFIED requires exact binary identification, current volume identity,
    acceptable security review and redistribution eligibility in a future
    guarded workflow. START_AUTHORIZED additionally requires fresh, independent
    outbound and upload authorization and bounded runtime admission. The
    lifecycle cannot prove any of those facts or perform an upload.

    Recovery must reconcile and interrupt a persisted active/verified job
    before re-verifying. No stored state permits automatic worker restart.
    BLOCKED, FINISHED and CANCELLED are terminal for that plan identity.
    """
    if not isinstance(state, State) or not isinstance(event, Event):
        raise ValueError("Invalid seeding state or event")
    try:
        return _TRANSITIONS[state, event]
    except KeyError as exc:
        raise PermissionError("Seeding transition denied") from exc
