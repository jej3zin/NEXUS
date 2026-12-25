"""In-memory volume observation state; no scheduling or write authorization."""
from dataclasses import dataclass, field
from threading import Lock


@dataclass
class VolumeObservation:
    """Invalidate existing task tickets on observed identity or availability changes."""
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

    def ticket(self) -> int:
        """Return an observation generation, not an authorization token."""
        with self._lock:
            if self._status != "available":
                raise RuntimeError("Volume unavailable")
            return self._generation

    def is_current(self, generation: int) -> bool:
        with self._lock:
            return (type(generation) is int and self._status == "available"
                    and generation == self._generation)
