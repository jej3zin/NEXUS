import sys
from time import monotonic

import pytest

from nexus.selfdev_process import MAX_LOG_BYTES, _supervise


def run(code, **kwargs):
    return _supervise([sys.executable, "-c", code], timeout=kwargs.pop("timeout", 3),
                      authorize=kwargs.pop("authorize", lambda: None), **kwargs)


def test_real_exit_and_combined_log():
    report = run("import sys; print('out'); print('err', file=sys.stderr); sys.exit(7)")
    assert report.outcome == "failed" and report.returncode == 7
    assert b"out" in report.output and b"err" in report.output


def test_real_pass():
    assert run("print('ok')").outcome == "passed"


def test_large_log_bounded_and_drained():
    report = run(f"import sys; sys.stdout.buffer.write(b'x'*{MAX_LOG_BYTES * 4})")
    assert report.outcome == "passed"
    assert len(report.output) == MAX_LOG_BYTES and report.truncated


def test_timeout_kills_child():
    started = monotonic()
    report = run("import time; time.sleep(30)", timeout=0.2)
    assert report.outcome == "timeout" and report.returncode < 0
    assert monotonic() - started < 3


def test_cancel_during_execution():
    started = monotonic()
    report = run("import time; time.sleep(30)", cancelled=lambda: monotonic() - started > 0.2)
    assert report.outcome == "cancelled" and report.returncode < 0


def test_revoke_during_execution():
    started = monotonic()
    def authorize():
        if monotonic() - started > 0.2:
            raise PermissionError("revoked")
    report = run("import time; time.sleep(30)", authorize=authorize)
    assert report.outcome == "cancelled" and report.returncode < 0


def test_denied_before_launch():
    def deny():
        raise PermissionError("denied")
    with pytest.raises(PermissionError):
        run("raise Exception('must not start')", authorize=deny)


def test_missing_executable():
    assert _supervise(["/nonexistent/nexus-test"], timeout=1, authorize=lambda: None).outcome == "unavailable"
