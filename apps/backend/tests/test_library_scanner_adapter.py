import pytest
from nexus.library_clamav_adapter import classify
from nexus.library_scanner_contract import Verdict
from nexus.library_scanner_limits import ScannerLimits
from nexus.library_scanner_runner import build_command

@pytest.mark.parametrize("changes,expected",[
    ({},Verdict.CLEAN),
    ({"coverage_verified":False},Verdict.SUSPICIOUS),
    ({"completed":False},Verdict.ERROR),
    ({"exit_code":1},Verdict.DETECTED),
    ({"exit_code":2},Verdict.ERROR),
    ({"exit_code":-9},Verdict.ERROR),
    ({"exit_code":True},Verdict.ERROR),
    ({"interrupted":True},Verdict.INTERRUPTED),
    ({"available":False},Verdict.UNAVAILABLE),
])
def test_verdict(changes,expected):
    assert classify(**(dict(exit_code=0,completed=True,coverage_verified=True)|changes)) is expected

@pytest.mark.parametrize("changes",[
    {"memory_bytes":1},{"cpu_percent":101},{"timeout_seconds":0},
    {"max_file_bytes":0},{"max_expanded_bytes":1},{"max_archive_depth":17},
    {"max_archive_files":10001},{"network":True},{"cpu_percent":True},
])
def test_limits(changes):
    with pytest.raises(ValueError):
        ScannerLimits(**changes)

def test_command():
    cmd=build_command(ScannerLimits())
    assert "--property=PrivateNetwork=yes" in cmd
    assert "--property=NoNewPrivileges=yes" in cmd
    assert "--property=MemoryMax=2147483648" in cmd
    assert "--property=CPUQuota=50%" in cmd
    assert "--property=RuntimeMaxSec=120" in cmd
    assert cmd[-1]=="/run/nexus-scanner/input"

def test_invalid_policy():
    with pytest.raises(ValueError):
        build_command({})
