"""Scanner evidence contract. A clean verdict is not proof of safety."""
from dataclasses import dataclass
from enum import Enum
import re

class Verdict(str,Enum):
    CLEAN="clean"
    DETECTED="detected"
    SUSPICIOUS="suspicious"
    UNAVAILABLE="unavailable"
    ERROR="error"
    INTERRUPTED="interrupted"

@dataclass(frozen=True)
class Evidence:
    verdict: Verdict
    sha256: str
    size: int
    engine: str
    engine_version: str
    signatures_version: str
    policy_id: str

def validate_evidence(evidence,*,sha256,size,policy_id):
    if type(evidence) is not Evidence or not isinstance(evidence.verdict,Verdict):
        raise ValueError("Invalid scanner evidence")
    if not isinstance(sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",sha256):
        raise ValueError("Invalid expected digest")
    if type(size) is not int or size<0 or type(evidence.size) is not int:
        raise ValueError("Invalid size")
    if evidence.sha256!=sha256 or evidence.size!=size or evidence.policy_id!=policy_id:
        raise ValueError("Evidence identity mismatch")
    for value in (evidence.engine,evidence.engine_version,evidence.signatures_version,evidence.policy_id):
        if not isinstance(value,str) or not 1<=len(value)<=256 or any(ord(c)<32 for c in value):
            raise ValueError("Invalid evidence metadata")
    if evidence.verdict is Verdict.CLEAN and any(value.strip().casefold() in ("", "unverified", "unknown") for value in (evidence.engine_version,evidence.signatures_version)):
        raise ValueError("Clean evidence requires identified scanner and signatures")
    return evidence

def scan_event(evidence,*,sha256,size,policy_id):
    from .library_quarantine_state import Event
    validated=validate_evidence(evidence,sha256=sha256,size=size,policy_id=policy_id)
    return {
        Verdict.CLEAN:Event.SCAN_CLEAN,
        Verdict.DETECTED:Event.SCAN_DETECTED,
        Verdict.SUSPICIOUS:Event.SCAN_SUSPICIOUS,
    }.get(validated.verdict,Event.SCAN_ERROR)
