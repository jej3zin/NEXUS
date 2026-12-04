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
