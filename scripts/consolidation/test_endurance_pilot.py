import importlib.util
from pathlib import Path
import pytest

path = Path(__file__).with_name("endurance_pilot.py")
spec = importlib.util.spec_from_file_location("endurance_pilot", path)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def sample():
    return {"ram_available_mib": 4096, "swap_used_mib": 2048,
            "disk_free_mib": 20000, "disk_inodes": 10000,
            "tmp_free_mib": 1024, "gpu": [[40, 200, 4096, 0]], "cpu_temp_c": 65}


def test_normal_limits():
    pilot.enforce(sample(), 2048)


@pytest.mark.parametrize("key,value", [
    ("ram_available_mib", 2047), ("swap_used_mib", 4097),
    ("disk_free_mib", 10239), ("disk_inodes", 999),
    ("tmp_free_mib", 511), ("gpu", [[85, 200, 4096, 0]]),
    ("cpu_temp_c", 95),
])
def test_stop_limits(key, value):
    state = sample()
    state[key] = value
    with pytest.raises(RuntimeError):
        pilot.enforce(state, 2048)


def test_absolute_swap_limit():
    state = sample()
    state["swap_used_mib"] = 8193
    with pytest.raises(RuntimeError):
        pilot.enforce(state, 8192)


def test_decimal_gpu_telemetry():
    rows = pilot.parse_gpu_rows(["41.31, 26, 4096, 0", "84.99, 20.5, 4096, 12.5"])
    assert rows == [[41.31, 26, 4096, 0], [84.99, 20.5, 4096, 12.5]]
    state = sample()
    state["gpu"] = rows
    pilot.enforce(state, 2048)


@pytest.mark.parametrize("temperature", ["85.00", "85.01"])
def test_fractional_temperature_does_not_bypass_limit(temperature):
    state = sample()
    state["gpu"] = pilot.parse_gpu_rows([f"{temperature}, 26, 4096, 0"])
    with pytest.raises(RuntimeError, match="GPU temperature limit"):
        pilot.enforce(state, 2048)


@pytest.mark.parametrize("rows", [
    [], ["N/A, 26, 4096, 0"], ["nan, 26, 4096, 0"],
    ["inf, 26, 4096, 0"], ["41.31, -0.1, 4096, 0"],
    ["41.31, 4096.01, 4096, 0"], ["41.31, 0, 0, 0"],
    ["41.31, 26, 4096, 100.01"], ["41.31, 26, 4096"],
    ["-0.01, 26, 4096, 0"], ["151, 26, 4096, 0"],
    ["41.31, 26, 4096, -0.01"], ["41.31, 26, inf, 0"],
])
def test_invalid_gpu_rows_fail_closed(rows):
    with pytest.raises(RuntimeError, match="GPU telemetry"):
        pilot.parse_gpu_rows(rows)


def test_pretest_duration_and_pilot_round_count():
    assert pilot.continue_rounds(2, 1000, 0)
    assert not pilot.continue_rounds(3, 0, 0)
    assert pilot.continue_rounds(350, 28799, pilot.PRETEST_SECONDS)
    assert not pilot.continue_rounds(350, 28800, pilot.PRETEST_SECONDS)


def test_clock_continuity():
    pilot.check_clock((10, 20), (15, 25))


@pytest.mark.parametrize("current", [(41, 51), (15, 30), (9, 19)])
def test_clock_discontinuity(current):
    with pytest.raises(RuntimeError):
        pilot.check_clock((10, 20), current)


def test_cpu_percent():
    assert pilot.cpu_percent((100, 40), (200, 65)) == 75
    with pytest.raises(RuntimeError):
        pilot.cpu_percent((100, 40), (200, 141))


def test_missing_worker_evidence(tmp_path):
    path = tmp_path / "round-1.log"
    path.write_text('{"event":"round_workload_pass","round":1}\n')
    with pytest.raises(RuntimeError, match="Missing workload"):
        pilot.worker_evidence(path, 1)


def test_complete_worker_evidence(tmp_path):
    import json
    path = tmp_path / "round-1.log"
    events = [{"event": "step", "round": 1, "label": label, "seconds": 1.2}
              for label in ("selection", "agent", "planner", "chat", "embedding", "memory", "benchmark")]
    events += [{"event": "benchmark", "round": 1, "median_ms": 3000, "exact": 3},
               {"event": "round_workload_pass", "round": 1}]
    path.write_text("\n".join(json.dumps(event) for event in events))
    assert pilot.worker_evidence(path, 1) == events


def test_72h_mode():
    assert pilot.run_spec(soak=True) == (259200, 1080, "ENDURANCE_SOAK_72H_PASS")
    assert pilot.run_spec(pretest=True) == (28800, 120, "ENDURANCE_PRETEST_8H_PASS")
    assert pilot.run_spec() == (0, 3, "ENDURANCE_PILOT_PASS")
    with pytest.raises(RuntimeError):
        pilot.run_spec(pretest=True, soak=True)


@pytest.mark.parametrize("elapsed,rounds", [(259199.99, 1080), (259200, 1079)])
def test_72h_completion_rejects_short_run(elapsed, rounds):
    with pytest.raises(RuntimeError, match="duration or workload"):
        pilot.require_completion(elapsed, rounds, pilot.SOAK_SECONDS, pilot.MIN_SOAK_ROUNDS)


def test_72h_completion_boundary():
    pilot.require_completion(259200, 1080, pilot.SOAK_SECONDS, pilot.MIN_SOAK_ROUNDS)
    assert pilot.continue_rounds(1080, 259199, pilot.SOAK_SECONDS)
    assert not pilot.continue_rounds(1080, 259200, pilot.SOAK_SECONDS)


def test_stable_children_order_independent():
    first = pilot.stable_children(None, [(10, 100), (11, 110)])
    assert pilot.stable_children(first, [(11, 110), (10, 100)]) == first


@pytest.mark.parametrize("children", [[(10, 100)], [(10, 100), (10, 100)],
                                        [(10, 100), (12, 110)], [(10, 100), (11, 111)]])
def test_changed_process_identity_rejected(children):
    with pytest.raises(RuntimeError):
        pilot.stable_children(((10, 100), (11, 110)), children)


def test_range_and_growth_summary():
    summary = {}
    for value in (10, 5, None, 20, 12):
        pilot.update_range(summary, "rss", value)
    assert summary == {"rss": {"min": 5, "max": 20, "last": 12}}
    warm = {10: {"rss_kib": 100, "fds": 5}}
    latest = {10: {"rss_kib": 120, "fds": 4}}
    assert pilot.process_growth(warm, latest) == [{"pid": 10, "rss_delta_kib": 20, "fds_delta": -1}]
    with pytest.raises(RuntimeError):
        pilot.process_growth(warm, {})


def test_checkout_verification_preserved(monkeypatch):
    seen = []
    monkeypatch.setattr(pilot, "verify_head", seen.append)
    pilot.verify_candidate("a"*40)
    assert seen == ["a"*40]


@pytest.mark.parametrize("sha,digest", [("bad", "b"*64), ("a"*40, "bad")])
def test_packaged_identity_must_be_valid(sha, digest):
    with pytest.raises(RuntimeError, match="Invalid release"):
        pilot.verify_candidate(sha, digest)


def test_packaged_mode_refuses_host_interpreter(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot, "REPO", tmp_path)
    with pytest.raises(RuntimeError, match="Packaged interpreter"):
        pilot.verify_candidate("a"*40, "b"*64)


def test_packaged_candidate_uses_real_tree_integrity(tmp_path, monkeypatch):
    import sys
    import types

    # Load the production integrity implementation without importing the
    # packaged fixture's fake executable or touching the installed release.
    spec = importlib.util.spec_from_file_location(
        "nexus.startup_integrity", pilot.BACKEND / "nexus/startup_integrity.py")
    integrity = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(integrity)
    monkeypatch.setitem(sys.modules, "nexus", types.ModuleType("nexus"))
    monkeypatch.setitem(sys.modules, "nexus.startup_integrity", integrity)

    sha = "a"*40
    python = tmp_path / "runtime/python/bin/python3.12"
    python.parent.mkdir(parents=True)
    python.write_bytes(b"synthetic interpreter")
    (tmp_path / "approved-release").write_text(sha+"\n")
    script = tmp_path / "runner.py"
    script.write_text("fixture")
    monkeypatch.setattr(pilot, "REPO", tmp_path)
    monkeypatch.setattr(pilot.sys, "executable", str(python))
    digest = integrity.tree_digest(tmp_path)
    pilot.verify_candidate(sha, digest)
    with pytest.raises(RuntimeError, match="SHA mismatch"):
        pilot.verify_candidate("b"*40, digest)
    script.write_text("changed")
    with pytest.raises(PermissionError, match="integrity mismatch"):
        pilot.verify_candidate(sha, digest)


def test_managed_cuda_loader_is_fixed_and_scoped():
    env = {"PATH": "/usr/bin", "HOME": "/work/home"}
    result = pilot.ollama_environment(env, managed_cuda=True)
    assert result == {**env, "LD_LIBRARY_PATH": "/usr/lib/ollama:/opt/cuda/lib64"}
    assert "LD_LIBRARY_PATH" not in env
    assert pilot.ollama_environment(env, managed_cuda=False) == env
    assert "LD_LIBRARY_PATH" not in pilot.launcher_environment(env, packaged=True)
    assert pilot.ollama_environment(
        {**env, "LD_LIBRARY_PATH": "/untrusted"}, managed_cuda=True
    )["LD_LIBRARY_PATH"] == "/usr/lib/ollama:/opt/cuda/lib64"
