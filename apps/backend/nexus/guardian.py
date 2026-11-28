from dataclasses import dataclass
from enum import Enum

class Decision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    APPROVAL_REQUIRED = "approval_required"

@dataclass(frozen=True)
class Policy:
    allowed: frozenset[str] = frozenset()
    approval_required: frozenset[str] = frozenset()

    def evaluate(self, action: str) -> Decision:
        if action in self.approval_required:
            return Decision.APPROVAL_REQUIRED
        if action in self.allowed:
            return Decision.ALLOW
        return Decision.DENY

    def require(self, action: str) -> None:
        if self.evaluate(action) != Decision.ALLOW:
            raise PermissionError(action)
