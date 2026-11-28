from dataclasses import dataclass, field
from typing import Callable

@dataclass
class EventBus:
    _handlers: dict[str, list[Callable]] = field(default_factory=dict)

    def subscribe(self, topic: str, handler: Callable) -> None:
        self._handlers.setdefault(topic, []).append(handler)

    def publish(self, topic: str, payload: dict) -> None:
        for handler in tuple(self._handlers.get(topic, ())):
            handler(dict(payload))

@dataclass(frozen=True)
class Guardian:
    allowed: frozenset[str] = frozenset({"health.read", "models.read", "chat.generate", "memory.read", "memory.write", "memory.delete"})

    def require(self, action: str) -> None:
        if action not in self.allowed:
            raise PermissionError(action)

@dataclass
class Core:
    events: EventBus = field(default_factory=EventBus)
    guardian: Guardian = field(default_factory=Guardian)
