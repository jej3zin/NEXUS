from types import SimpleNamespace
import pytest
from test_library_directory_pagination import setup
from nexus import library_catalog_availability as availability

@pytest.mark.parametrize("status,expected",[
    ("available","unverified"),
    ("disconnected","volume_disconnected"),
    ("blocked","volume_unavailable"),
])
def test_availability(setup,monkeypatch,status,expected):
    root,db,g=setup
    monkeypatch.setattr(availability,"inspect_volume",lambda *a:SimpleNamespace(status=status))
    result=availability.guarded_availability(g,db,"A",str(root),cancelled=lambda:False)
    assert result.volume_status==status
    assert result.scan_status=="running"
    assert result.location_status==expected

def test_cancel(setup,monkeypatch):
    root,db,g=setup
    monkeypatch.setattr(availability,"inspect_volume",lambda *a:pytest.fail("Unexpected probe"))
    with pytest.raises(PermissionError):
        availability.guarded_availability(g,db,"A",str(root),cancelled=lambda:True)
