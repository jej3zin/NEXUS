from hashlib import sha256

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.selfdev_inventory import ACTION, MAX_FILE_BYTES, MAX_TOTAL_BYTES, inspect_sources


@pytest.fixture
def guardian(tmp_path):
    return RuntimeGuardian(tmp_path / "guardian.db", Policy(
        allowed=frozenset({ACTION, "guardian.stop", "guardian.resume"})
    ))


def inspect(guardian, snapshots, allowed=None):
    return inspect_sources(guardian, allowed_paths=(
        frozenset(snapshots) if allowed is None else allowed
    ), snapshots=snapshots)


def test_inventory_without_execution(guardian):
    data = b"raise RuntimeError('must not execute')\nclass A: pass\nasync def f(): pass\n"
    result = inspect(guardian, {"module.py": data})
    assert result["parsed"] == 1
    assert result["requires_review"] == 0
    assert result["execution_performed"] is False
    record = result["files"][0]
    assert record["sha256"] == sha256(data).hexdigest()
    assert record["top_level_functions"] == 1
    assert record["top_level_classes"] == 1
    assert record["lines"] == 3


def test_invalid_sources(guardian):
    result = inspect(guardian, {"b.py": b"def broken(", "a.py": b"\xff"})
    assert result["requires_review"] == 2
    assert [f["status"] for f in result["files"]] == ["invalid_encoding", "invalid_syntax"]


def test_scope_denied(guardian):
    with pytest.raises(PermissionError):
        inspect(guardian, {"module.py": b"pass"}, allowed=frozenset())


@pytest.mark.parametrize("path", ["../module.py", "/module.py", ".git/config", "module.txt"])
def test_invalid_path(guardian, path):
    with pytest.raises(ValueError):
        inspect(guardian, {path: b"pass"})


@pytest.mark.parametrize("data", ["pass", bytearray(b"pass"), b"x" * (MAX_FILE_BYTES + 1)])
def test_invalid_bytes(guardian, data):
    with pytest.raises(ValueError):
        inspect(guardian, {"module.py": data})


def test_total_limit(guardian):
    data = b"#" * MAX_FILE_BYTES
    snapshots = {f"m{i}.py": data for i in range(MAX_TOTAL_BYTES // MAX_FILE_BYTES + 1)}
    with pytest.raises(ValueError, match="total"):
        inspect(guardian, snapshots)


@pytest.mark.parametrize("count", [0, 33])
def test_count_limit(guardian, count):
    with pytest.raises(ValueError, match="count"):
        inspect(guardian, {f"m{i}.py": b"pass" for i in range(count)})


def test_default_deny(tmp_path):
    denied = RuntimeGuardian(tmp_path / "denied.db", Policy())
    with pytest.raises(PermissionError):
        inspect(denied, {"module.py": b"pass"})


def test_stop(guardian):
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        inspect(guardian, {"module.py": b"pass"})
    guardian.set_stopped(False)
    assert inspect(guardian, {"module.py": b"pass"})["parsed"] == 1
