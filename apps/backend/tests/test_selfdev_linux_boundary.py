"""Opt-in Linux DAC integration test, for a disposable root-owned test environment only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest

from nexus import selfdev_boundary

MAINTENANCE_UID = 61000
AGENT_UID = 61001

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or os.geteuid() != 0
    or os.environ.get("NEXUS_TEST_LINUX_UIDS") != "1",
    reason="Requires explicit opt-in in a disposable privileged Linux test environment",
)

# Fixed test-only program. No candidate code, shell, network or real NEXUS data.
PROBE = '''
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from boundary import check_maintenance_boundary
storage = Path(sys.argv[2])
result = {"uids": list(os.getresuid()), "groups": os.getgroups()}
try:
    check_maintenance_boundary(maintenance_uid=61000, agent_uid=61001, storage=storage)
    result["boundary"] = True
except PermissionError:
    result["boundary"] = False
for name in ("review.db", "guardian.db"):
    for label, flags in (("read", os.O_RDONLY), ("write", os.O_WRONLY)):
        try:
            fd = os.open(storage / name, flags | os.O_NOFOLLOW)
        except PermissionError:
            result[name + ":" + label] = False
        else:
            os.close(fd)
            result[name + ":" + label] = True
print(json.dumps(result))
'''


@pytest.fixture
def storage_fixture():
    # /var/lib has non-world-writable ancestors, unlike /tmp. No accounts are created.
    with tempfile.TemporaryDirectory(prefix="nexus-boundary-test-", dir="/var/lib") as tmp:
        root = Path(tmp)
        root.chmod(0o755)
        source = root / "boundary.py"
        shutil.copyfile(selfdev_boundary.__file__, source)
        source.chmod(0o644)
        storage = root / "maintenance"
        storage.mkdir(mode=0o700)
        for name in ("review.db", "guardian.db"):
            path = storage / name
            path.write_bytes(b"synthetic test fixture; not a live database")
            path.chmod(0o600)
            os.chown(path, MAINTENANCE_UID, MAINTENANCE_UID)
        os.chown(storage, MAINTENANCE_UID, MAINTENANCE_UID)
        yield root, storage


def probe(fixture, uid):
    root, storage = fixture
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", PROBE, str(root), str(storage)],
        user=uid, group=uid, extra_groups=[], cwd=root,
        capture_output=True, text=True, timeout=10, check=True,
    )
    data = json.loads(result.stdout)
    assert data["uids"] == [uid] * 3 and data["groups"] == []
    return data


def test_distinct_linux_uids_enforce_private_storage(storage_fixture):
    maintainer = probe(storage_fixture, MAINTENANCE_UID)
    agent = probe(storage_fixture, AGENT_UID)
    assert maintainer["boundary"] is True
    assert agent["boundary"] is False
    for name in ("review.db", "guardian.db"):
        for operation in ("read", "write"):
            assert maintainer[name + ":" + operation] is True
            assert agent[name + ":" + operation] is False


def test_actual_unsafe_permissions_fail_preflight(storage_fixture):
    _, storage = storage_fixture
    (storage / "review.db").chmod(0o644)
    assert probe(storage_fixture, MAINTENANCE_UID)["boundary"] is False
