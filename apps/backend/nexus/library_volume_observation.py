"""In-memory volume observation state; no scheduling or write authorization."""
from dataclasses import dataclass, field
from threading import Lock
from secrets import token_hex


@dataclass(frozen=True)
class ObservationTicket:
    instance: str
    generation: int


@dataclass
class VolumeObservation:
    """Invalidate existing task tickets on observed identity or availability changes."""
    _instance: str = field(default_factory=lambda: token_hex(32), init=False)
    _identity: tuple[str, str] | None = field(default=None, init=False)
    _status: str = field(default="blocked", init=False)
    _generation: int = field(default=0, init=False)
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)

    def observe(self, uuid: str, mountpoint: str, status: str) -> int:
        if status not in {"available", "disconnected", "blocked"}:
            status = "blocked"
        identity = (uuid, mountpoint)
        with self._lock:
            if identity != self._identity or status != self._status:
                self._generation += 1
                self._identity = identity
                self._status = status
            return self._generation

    def ticket(self) -> ObservationTicket:
        """Return an observation generation, not an authorization token."""
        with self._lock:
            if self._status != "available":
                raise RuntimeError("Volume unavailable")
            return ObservationTicket(self._instance, self._generation)

    def is_current(self, ticket: ObservationTicket) -> bool:
        with self._lock:
            return (type(ticket) is ObservationTicket and self._status == "available"
                    and ticket.instance == self._instance
                    and ticket.generation == self._generation)
