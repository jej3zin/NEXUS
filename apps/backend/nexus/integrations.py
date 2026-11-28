from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from threading import RLock

class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")
    version: str = Field(pattern=r"^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$")
    protocol: Literal["builtin", "mcp", "http"]
    capability: Literal["memory.search", "external.read"]

class Registry:
    def __init__(self):
        self.lock = RLock()
        self.items = {}
        self.enabled = set()
        self.register(Manifest(id="memory-search",version="1.0.0",protocol="builtin",capability="memory.search"))

    def register(self, manifest):
        with self.lock:
            if manifest.id in self.items or len(self.items)>=100:
                raise ValueError("Duplicate or full registry")
            if (manifest.protocol=="builtin") != (manifest.capability=="memory.search"):
                raise ValueError("Invalid capability")
            self.items[manifest.id]=manifest

    def list(self):
        with self.lock:
            return [dict(m.model_dump(),enabled=m.id in self.enabled) for m in self.items.values()]

    def toggle(self, item, enabled):
        with self.lock:
            m=self.items[item]
            if enabled and (m.id!="memory-search" or m.protocol!="builtin"):
                raise PermissionError("External transport not enabled")
            if enabled:
                self.enabled.add(item)
            else:
                self.enabled.discard(item)

    def invoke(self, item, query, memory, guardian):
        with self.lock:
            guardian.require("integrations.invoke")
            if item!="memory-search" or item not in self.enabled:
                raise PermissionError("Plugin unavailable")
            guardian.require("memory.read")
            return memory.search(query,limit=5)
