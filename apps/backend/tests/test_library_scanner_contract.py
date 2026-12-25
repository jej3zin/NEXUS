from dataclasses import replace
import pytest
from nexus.library_scanner_contract import Evidence,Verdict,scan_event,validate_evidence
from nexus.library_quarantine_state import Event

BASE=Evidence(Verdict.CLEAN,"a"*64,12,"fixture","1","2026-12-25","policy-1")
EXPECTED=dict(sha256="a"*64,size=12,policy_id="policy-1")

@pytest.mark.parametrize("verdict,event",[
    (Verdict.CLEAN,Event.SCAN_CLEAN),
    (Verdict.DETECTED,Event.SCAN_DETECTED),
    (Verdict.SUSPICIOUS,Event.SCAN_SUSPICIOUS),
    (Verdict.UNAVAILABLE,Event.SCAN_ERROR),
    (Verdict.ERROR,Event.SCAN_ERROR),
    (Verdict.INTERRUPTED,Event.SCAN_ERROR),
])
def test_mapping(verdict,event):
    assert scan_event(replace(BASE,verdict=verdict),**EXPECTED) is event

@pytest.mark.parametrize("changes",[
    {"sha256":"b"*64},{"size":13},{"size":True},{"policy_id":"other"},
    {"engine":""},{"engine_version":""},{"signatures_version":""},
    {"engine":"bad\nname"},{"engine":"x"*257},{"verdict":"clean"},
])
def test_invalid_evidence(changes):
    with pytest.raises(ValueError):
        validate_evidence(replace(BASE,**changes),**EXPECTED)

@pytest.mark.parametrize("changes",[{"sha256":"bad"},{"size":True},{"size":-1}])
def test_invalid_expected_identity(changes):
    with pytest.raises(ValueError):
        validate_evidence(BASE,**(EXPECTED|changes))

def test_invalid_object():
    with pytest.raises(ValueError):
        validate_evidence(None,**EXPECTED)
