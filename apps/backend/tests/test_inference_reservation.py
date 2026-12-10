import multiprocessing
import os

import pytest

from nexus.inference_reservation import (
    InferenceBusy, LOCK, MARKER, normal_inference, endurance_reservation,
    recover_reservation,
)

RUN = "a"*32


@pytest.fixture
def managed(tmp_path):
    path = tmp_path/"managed"
    path.mkdir(mode=0o700)
    return path


def test_shared_admission_blocks_endurance(managed):
    with normal_inference(managed), normal_inference(managed):
        with pytest.raises(InferenceBusy):
            with endurance_reservation(managed, RUN):
                pytest.fail("Concurrent G6 admitted")
    with endurance_reservation(managed, RUN) as (check, finish):
        check()
        with pytest.raises(InferenceBusy):
            with normal_inference(managed):
                pytest.fail("Concurrent inference admitted")
        with pytest.raises(PermissionError):
            finish(cleanup_verified=False)
        finish(cleanup_verified=True)
        with pytest.raises(PermissionError):
            check()
    with normal_inference(managed):
        pass


def test_interruption_retains_marker(managed):
    with pytest.raises(RuntimeError):
        with endurance_reservation(managed, RUN):
            raise RuntimeError("Interrupted")
    assert (managed/MARKER).read_text() == RUN+"\n"
    with pytest.raises(InferenceBusy):
        with normal_inference(managed):
            pass
    with pytest.raises(InferenceBusy):
        with endurance_reservation(managed, "b"*32):
            pass
    with pytest.raises(PermissionError):
        recover_reservation(managed, RUN, verify_quiescent=lambda _: False)
    with pytest.raises(PermissionError):
        recover_reservation(managed, "b"*32, verify_quiescent=lambda _: True)
    recover_reservation(managed, RUN, verify_quiescent=lambda run: run == RUN)
    with normal_inference(managed):
        pass


def _crash_worker(managed):
    with endurance_reservation(managed, RUN):
        os._exit(17)


def test_real_process_exit_preserves_recovery_marker(managed):
    ctx = multiprocessing.get_context("spawn")
    child = ctx.Process(target=_crash_worker, args=(managed,))
    child.start()
    child.join(10)
    try:
        assert child.exitcode == 17
        with pytest.raises(InferenceBusy):
            with normal_inference(managed):
                pytest.fail("Orphaned G6 marker ignored")
        recover_reservation(managed, RUN, verify_quiescent=lambda _: True)
        with normal_inference(managed):
            pass
    finally:
        if child.is_alive():
            child.kill()
            child.join()


@pytest.mark.parametrize("name", [LOCK, MARKER])
def test_symlink_refused(managed, name):
    target = managed/"target"
    target.write_text(RUN+"\n")
    target.chmod(0o600)
    (managed/name).symlink_to(target)
    with pytest.raises(OSError):
        with normal_inference(managed):
            pytest.fail("Unsafe reservation adopted")


def test_invalid_marker_fails_closed(managed):
    path = managed/MARKER
    path.write_text("partial")
    path.chmod(0o600)
    with pytest.raises(PermissionError):
        with normal_inference(managed):
            pytest.fail("Invalid recovery marker ignored")


def test_replaced_lock_detected(managed):
    with endurance_reservation(managed, RUN) as (check, finish):
        (managed/LOCK).rename(managed/"old.lock")
        (managed/LOCK).touch(mode=0o600)
        with pytest.raises(PermissionError):
            check()
        with pytest.raises(PermissionError):
            finish(cleanup_verified=True)
    assert (managed/MARKER).exists()


def test_reservation_observation_does_not_create_lock(managed):
    from nexus.inference_reservation import reservation_status
    assert reservation_status(managed) == {"state": "no_marker_observed", "run_id": None}
    assert not list(managed.iterdir())


def test_reservation_observation_distinguishes_busy_and_orphan(managed):
    from nexus.inference_reservation import reservation_status
    with endurance_reservation(managed, RUN):
        assert reservation_status(managed) == {"state": "lease_busy", "run_id": None}
    marker = managed/MARKER
    before = marker.read_bytes()
    assert reservation_status(managed) == {"state": "recovery_pending", "run_id": RUN}
    assert marker.read_bytes() == before
    recover_reservation(managed, RUN, verify_quiescent=lambda run: run == RUN)
    assert reservation_status(managed) == {"state": "no_marker_observed", "run_id": None}


def test_reservation_observation_refuses_marker_without_lock(managed):
    from nexus.inference_reservation import reservation_status
    (managed/MARKER).write_text(RUN+"\n")
    (managed/MARKER).chmod(0o600)
    with pytest.raises(PermissionError):
        reservation_status(managed)
    assert not (managed/LOCK).exists()


def test_reservation_observation_refuses_corruption(managed):
    from nexus.inference_reservation import reservation_status
    with endurance_reservation(managed, RUN):
        pass
    (managed/MARKER).write_text("invalid")
    with pytest.raises(PermissionError):
        reservation_status(managed)
    assert (managed/MARKER).read_text() == "invalid"


def test_intent_callback_precedes_marker_and_holds_exclusive_lease(managed):
    observations = []

    def intent():
        assert not (managed/MARKER).exists()
        with pytest.raises(InferenceBusy):
            with normal_inference(managed):
                pytest.fail("Inference admitted during G6 intent publication")
        observations.append("intent")

    with endurance_reservation(managed, RUN, before_marker=intent) as (_, finish):
        assert observations == ["intent"]
        assert (managed/MARKER).read_text() == RUN+"\n"
        finish(cleanup_verified=True)


def test_failed_intent_publication_does_not_create_marker(managed):
    def intent():
        raise OSError("Synthetic ledger failure")

    with pytest.raises(OSError, match="Synthetic ledger failure"):
        with endurance_reservation(managed, RUN, before_marker=intent):
            pytest.fail("Workload admitted without recorded intent")
    assert not (managed/MARKER).exists()
    with normal_inference(managed):
        pass


def test_host_diagnostics_respect_managed_reservation(tmp_path, monkeypatch):
    from pathlib import Path
    from nexus.inference_reservation import host_diagnostic_inference

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    managed = tmp_path/".local/share/nexus/managed"
    managed.mkdir(parents=True, mode=0o700)
    with host_diagnostic_inference():
        with pytest.raises(InferenceBusy):
            with endurance_reservation(managed, RUN):
                pytest.fail("G6 entered during diagnostic")
    with endurance_reservation(managed, RUN) as (_, finish):
        with pytest.raises(InferenceBusy):
            with host_diagnostic_inference():
                pytest.fail("Diagnostic entered during G6")
        finish(cleanup_verified=True)


def test_standalone_diagnostic_does_not_create_managed_storage(tmp_path, monkeypatch):
    from pathlib import Path
    from nexus.inference_reservation import host_diagnostic_inference

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    with host_diagnostic_inference():
        pass
    assert not (tmp_path/".local").exists()
