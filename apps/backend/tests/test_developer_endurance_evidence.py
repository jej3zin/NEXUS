import json

import pytest

from nexus.developer_endurance import EndurancePlan
from nexus.developer_endurance_evidence import read_completion, STEPS


@pytest.fixture
def evidence(tmp_path):
    p = EndurancePlan("a"*40, "b"*64, "c"*64, "pilot")
    events = [{"event": "root", "commit": p.release_sha, "duration_seconds": 0,
               "minimum_rounds": 3, "rounds": 3, "path": "/fixture"},
              {"event": "baseline"}]
    for n in range(1, 4):
        events.append({"event": "sample"})
        events.extend({"event": "step", "round": n, "label": s, "seconds": 1.0}
                      for s in STEPS)
        events.append({"event": "benchmark", "round": n, "exact": 3})
        events.append({"event": "round_pass", "round": n, "elapsed_seconds": n*10})
    events.extend([{"event": "endurance_summary", "rounds": 3, "samples": 3,
                    "benchmark_exact_matches": 9},
                   {"event": p.pass_event, "root": "/fixture", "rounds": 3,
                    "elapsed_seconds": 30.1}])
    tmp_path.chmod(0o700)
    return p, tmp_path / "run.log", events


def write(path, events):
    path.write_text("".join(json.dumps(row)+"\n" for row in events))
    path.chmod(0o600)


def test_reconciled_completion(evidence):
    p, path, events = evidence
    write(path, events)
    result = read_completion(p, path, exit_code=0)
    assert result == {"observed_scope": p.scope(), "elapsed_seconds": 30.1,
                      "rounds": 3, "samples": 3, "exact_matches": 9,
                      "pass_event": p.pass_event, "exit_code": 0}


@pytest.mark.parametrize("case", ["missing_final", "duplicate_final", "wrong_sha",
                                  "wrong_step", "wrong_summary", "wrong_round",
                                  "wrong_benchmark", "wrong_root", "short_elapsed",
                                  "missing_baseline", "extra_event", "nan"])
def test_reject_inconsistent_evidence(evidence, case):
    p, path, events = evidence
    if case == "missing_final":
        events.pop()
    elif case == "duplicate_final":
        events.append(events[-1])
    elif case == "wrong_sha":
        events[0]["commit"] = "d"*40
    elif case == "wrong_step":
        next(row for row in events if row["event"] == "step")["label"] = "memory"
    elif case == "wrong_summary":
        events[-2]["samples"] += 1
    elif case == "wrong_round":
        next(row for row in events if row["event"] == "round_pass")["round"] = 2
    elif case == "wrong_benchmark":
        next(row for row in events if row["event"] == "benchmark")["exact"] = 2
    elif case == "wrong_root":
        events[-1]["root"] = "/other"
    elif case == "short_elapsed":
        events[-1]["elapsed_seconds"] = 1
    elif case == "missing_baseline":
        events.pop(1)
    elif case == "extra_event":
        events.insert(2, {"event": "unknown"})
    elif case == "nan":
        events[-1]["elapsed_seconds"] = float("nan")
    write(path, events)
    with pytest.raises(ValueError):
        read_completion(p, path, exit_code=0)


def test_reject_nonzero_exit_and_symlink(evidence):
    p, path, events = evidence
    write(path, events)
    with pytest.raises(ValueError):
        read_completion(p, path, exit_code=1)
    link = path.with_name("link.log")
    link.symlink_to(path)
    with pytest.raises(PermissionError):
        read_completion(p, link, exit_code=0)


def test_reject_duplicate_fields(evidence):
    p, path, events = evidence
    write(path, events)
    raw = path.read_text().replace('"event": "baseline"', '"event": "baseline", "event": "baseline"')
    path.write_text(raw)
    with pytest.raises(ValueError, match="Duplicate"):
        read_completion(p, path, exit_code=0)
