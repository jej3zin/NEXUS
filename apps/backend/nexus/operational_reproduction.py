"""Bounded detector replay, never fault injection against a live profile."""
from dataclasses import replace
from time import monotonic

SIGNALS = frozenset({
    "backend_rss_growth", "backend_fd_growth", "effective_ram_low",
    "disk_low", "system_tmp_low", "database_needs_review",
    "database_unavailable", "resource_metrics_unavailable",
})
MIB = 1024 ** 2
MAX_SAMPLES = 96


def replay(signal, *, cancelled=lambda: False, clock=monotonic):
    # Lazy import avoids the monitor/replay dependency cycle.
    from nexus.operational_monitor import Sample, Trends

    if signal not in SIGNALS:
        raise ValueError("Unknown reproduction scenario")
    start = clock()
    baseline = Sample(0, 1, 10, 100*MIB, 10, 8*1024*MIB, 8*1024*MIB,
                      0, 20*1024*MIB, 4*1024*MIB, None, "ok")
    changes = {
        "backend_rss_growth": {"rss_bytes": 200*MIB},
        "backend_fd_growth": {"fds": 50},
        "effective_ram_low": {"effective_ram_available": 100*MIB},
        "disk_low": {"disk_free": 100*MIB},
        "system_tmp_low": {"tmp_free": 100*MIB},
        "database_needs_review": {"database": "needs_review"},
        "database_unavailable": {"database": "unavailable"},
        "resource_metrics_unavailable": {"tmp_free": None},
    }[signal]
    control, simulated = Trends(), Trends()
    for i in range(MAX_SAMPLES):
        if cancelled():
            raise PermissionError("Reproduction revoked")
        if clock() - start >= 1:
            raise TimeoutError("Reproduction budget exhausted")
        clean = replace(baseline, at=i*60)
        control.add(clean)
        simulated.add(replace(clean, **changes) if i >= 70 else clean)
    detected = signal in simulated.active
    clean_control = not control.active
    return {"signal": signal, "kind": "synthetic_detector_replay",
            "state": "passed" if detected and clean_control else "failed",
            "samples_per_case": MAX_SAMPLES,
            "signal_detected": detected, "negative_control_passed": clean_control,
            "live_failure_reproduced": False, "root_cause_confirmed": False,
            "correction_validated": False}


def replay_active(signals, *, cancelled=lambda: False, clock=monotonic):
    """At most eight fixed scenarios, one global time budget, no inputs from models."""
    deadline = clock() + 1
    rows = []
    for signal in sorted(set(signals) & SIGNALS):
        if cancelled():
            raise PermissionError("Reproduction revoked")
        if clock() >= deadline:
            raise TimeoutError("Reproduction budget exhausted")
        def bounded():
            if clock() >= deadline:
                raise TimeoutError("Reproduction budget exhausted")
            return cancelled()
        rows.append(replay(signal, cancelled=bounded, clock=clock))
    return rows
