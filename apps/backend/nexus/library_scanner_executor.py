"""Trusted internal execution boundary. No unqualified process launch."""
from .library_scanner_contract import Evidence,Verdict

def unavailable_evidence(*,sha256,size,policy_id):
    return Evidence(Verdict.UNAVAILABLE,sha256,size,"clamav","unverified","unverified",policy_id)

def execute(fd,*,sha256,size,policy_id,cancelled):
    """Deny execution until the actual sandbox and scanner are qualified.

    A command template or caller-supplied boolean is not proof of isolation.
    This boundary deliberately does not launch clamscan or grant release.
    """
    if cancelled():
        return Evidence(Verdict.INTERRUPTED,sha256,size,"clamav","unverified","unverified",policy_id)
    return unavailable_evidence(sha256=sha256,size=size,policy_id=policy_id)
