from nexus import isolation

def test_missing_sandbox(monkeypatch):
    monkeypatch.setattr(isolation.shutil, "which", lambda *a, **k: None)
    assert isolation.isolated_probe() is False


def test_namespace_error_does_not_claim_guest_checks(monkeypatch):
    import subprocess

    monkeypatch.setattr(isolation.shutil, "which", lambda *a, **k: "/usr/bin/bwrap")
    monkeypatch.setattr(isolation.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        args=a[0], returncode=1, stdout=b"", stderr=b"bwrap: setting up uid map: Read-only file system",
    ))
    result = isolation.isolation_diagnostics()
    assert not result["available"]
    assert result["reason"] == "user_namespace_unavailable"
    assert set(result["checks"].values()) == {None}


def test_only_the_fixed_guest_report_can_verify_isolation(monkeypatch):
    import json
    import subprocess

    checks = {name: True for name in isolation.CHECKS}
    monkeypatch.setattr(isolation.shutil, "which", lambda *a, **k: "/usr/bin/bwrap")

    def run(args, **kwargs):
        assert args.count("--clearenv") == 1 and "--unshare-all" in args and "ALL" in args
        assert kwargs["env"] == {"NEXUS_ISOLATION_FIXTURE": "synthetic"}
        assert kwargs["timeout"] == 5
        assert not kwargs.get("shell")
        return subprocess.CompletedProcess(args, 0, json.dumps(checks).encode(), b"")

    monkeypatch.setattr(isolation.subprocess, "run", run)
    assert isolation.isolation_diagnostics()["available"]
    checks["network_namespace"] = False
    assert isolation.isolation_diagnostics()["reason"] == "guest_checks_failed"
    checks["network_namespace"] = "true"
    assert isolation.isolation_diagnostics()["reason"] == "invalid_probe_output"
