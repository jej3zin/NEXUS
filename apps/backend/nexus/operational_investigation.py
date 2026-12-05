"""Deterministic, read-only investigation of current operational evidence.

An observed symptom is not proof of a root cause. No commands, file paths,
user content, network, inference or execution authority are produced.
"""
from statistics import median
from nexus.operational_review import REVIEWS

MIB = 1024 ** 2
CHECKS = {
    "backend_rss_growth": (("retained_objects", "allocator_or_cache", "workload_change"),
                           ("compare_equivalent_workload", "inspect_allocation_lifetime", "reproduce_in_isolated_candidate")),
    "backend_fd_growth": (("unclosed_handles", "persistent_connections", "workload_change"),
                          ("compare_equivalent_workload", "inspect_handle_lifetime", "reproduce_in_isolated_candidate")),
    "effective_ram_low": (("host_pressure", "cgroup_limit", "concurrent_workload"),
                         ("compare_host_and_effective_ram", "review_concurrent_workload")),
    "disk_low": (("volume_capacity", "other_writers", "local_artifact_growth"),
                 ("review_volume_capacity", "review_artifact_retention")),
    "system_tmp_low": (("temporary_volume_capacity", "other_writers", "temporary_artifact_growth"),
                       ("review_temporary_capacity", "review_temporary_retention")),
    "database_needs_review": (("schema_incompatibility", "database_integrity_failure"),
                             ("verify_schema_and_integrity", "verify_recovery_copy")),
    "database_unavailable": (("database_busy", "database_access_failure", "check_timeout"),
                             ("repeat_bounded_database_check", "verify_recovery_copy")),
    "resource_metrics_unavailable": (("sensor_unavailable", "cgroup_observation_failure", "filesystem_observation_failure"),
                                    ("verify_collector_availability",)),
}
METRICS = {
    "backend_rss_growth": "rss_bytes",
    "backend_fd_growth": "fds",
    "effective_ram_low": "effective_ram_available",
    "disk_low": "disk_free",
    "system_tmp_low": "tmp_free",
}
THRESHOLDS = {"effective_ram_low": 512 * MIB, "disk_low": 1024 * MIB, "system_tmp_low": 256 * MIB}


def investigate(report, samples, baseline):
    """Use only the current continuous session and an established baseline."""
    state = report["state"]
    result = {"state": state, "findings": [], "root_cause_confirmed": False,
              "execution_allowed": False, "installation_allowed": False}
    if state not in ("observing", "needs_review") or not samples:
        return result
    last = samples[-1]
    recent = samples[-5:]
    for signal in sorted(set(report.get("signals", []))):
        if signal not in CHECKS or signal not in REVIEWS:
            continue
        hypotheses, checks = CHECKS[signal]
        category, priority = REVIEWS[signal]
        metric = METRICS.get(signal)
        evidence = {"sample_count": len(samples),
                    "window_seconds": round(last.at - samples[0].at, 1)}
        if metric:
            evidence.update(metric=metric, latest=getattr(last, metric))
        if signal in THRESHOLDS:
            evidence["threshold"] = THRESHOLDS[signal]
            evidence["scope"] = "effective_memory" if signal == "effective_ram_low" else "filesystem"
        if signal == "effective_ram_low":
            evidence["host_ram_available"] = last.host_ram_available
            # Distinguish reduced effective headroom without asserting a specific cgroup cause.
            evidence["effective_below_host"] = (
                None if last.host_ram_available is None or last.effective_ram_available is None
                else last.effective_ram_available < last.host_ram_available)
        if signal in ("backend_rss_growth", "backend_fd_growth"):
            evidence["scope"] = "backend_process"
            if baseline is not None and report.get("trend_ready"):
                base = baseline[1 if signal == "backend_rss_growth" else 2]
                current = median(getattr(sample, metric) for sample in recent)
                evidence.update(baseline=base, recent_median=current, delta=current-base,
                                baseline_age_seconds=round(last.at-baseline[0], 1))
        if signal.startswith("database_"):
            evidence["database"] = last.database
        if signal == "resource_metrics_unavailable":
            evidence["missing"] = [name for name in ("effective_ram_available", "tmp_free")
                                   if getattr(last, name) is None]
        result["findings"].append({
            "signal": signal, "category": category, "priority": priority,
            "evidence": evidence, "hypotheses": list(hypotheses),
            "verification_steps": list(checks), "cause_state": "unconfirmed",
        })
    return result
