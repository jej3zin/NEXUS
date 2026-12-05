"""Read-only triage connecting operational observations and Local CI evidence."""
from nexus.maintenance_plan import update_plan

# Fixed review categories, not instructions for a shell or an autonomous executor.
REVIEWS = {
    "database_needs_review": ("database_integrity", "owner_review"),
    "database_unavailable": ("database_access", "owner_review"),
    "effective_ram_low": ("memory_pressure", "owner_review"),
    "disk_low": ("storage_pressure", "owner_review"),
    "system_tmp_low": ("temporary_storage", "owner_review"),
    "resource_metrics_unavailable": ("telemetry_availability", "investigate"),
    "backend_rss_growth": ("backend_memory_trend", "investigate"),
    "backend_fd_growth": ("backend_descriptor_trend", "investigate"),
}


def review(report, *, candidate_reader=update_plan):
    state = report["state"]
    result = {
        "observation_state": state,
        "findings": [],
        "local_ci": {"state": "not_checked"},
        "owner_review_required": False,
        "execution_allowed": False,
        "installation_allowed": False,
    }
    if state in ("disabled", "paused"):
        return result
    if state in ("stale", "unavailable"):
        result["findings"].append({"signal": "observation_" + state,
                                  "review": "telemetry_availability", "priority": "investigate"})
    elif state == "needs_review":
        for signal in sorted(set(report.get("signals", []))):
            if signal in REVIEWS:
                category, priority = REVIEWS[signal]
                result["findings"].append({"signal": signal, "review": category, "priority": priority})
    result["owner_review_required"] = any(row["priority"] == "owner_review" for row in result["findings"])
    # Read local references only. Never fetch, stage, validate or run candidate code.
    # An update being available does not establish that it fixes a finding.
    candidate = candidate_reader()
    result["local_ci"] = candidate
    return result



def alert_snapshot(report):
    """Lightweight owner alerts only; never inspect candidate code or Git refs."""
    state = report["state"]
    latest = report.get("latest")
    if state not in ("observing", "needs_review") or not isinstance(latest, dict):
        return {"state": state, "active": [], "cleared": []}
    active = sorted(signal for signal in set(report.get("signals", []))
                    if signal in REVIEWS and REVIEWS[signal][1] == "owner_review")
    cleared = []
    # Absence of a signal is not proof of recovery. Require a fresh known
    # healthy metric and enough observations to establish the current window.
    if report.get("samples", 0) >= 3:
        mib = 1024 * 1024
        checks = {
            "database_needs_review": latest.get("database") == "ok",
            "database_unavailable": latest.get("database") == "ok",
            "effective_ram_low": type(latest.get("effective_ram_available")) is int
                and latest["effective_ram_available"] >= 512 * mib,
            "disk_low": type(latest.get("disk_free")) is int
                and latest["disk_free"] >= 1024 * mib,
            "system_tmp_low": type(latest.get("tmp_free")) is int
                and latest["tmp_free"] >= 256 * mib,
        }
        cleared = sorted(signal for signal, healthy in checks.items() if healthy and signal not in active)
    return {"state": state, "active": active, "cleared": cleared}
