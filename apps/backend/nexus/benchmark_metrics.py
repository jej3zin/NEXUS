"""Measures wall time locally and keeps provider-reported counters distinct."""

import hashlib
import json
import os
import platform
import statistics


def sample(document, elapsed_ns):
    count = document.get("eval_count")
    duration = document.get("eval_duration")
    measured = type(count) is int and 0 < count <= 1_048_576 and type(duration) is int and 0 < duration <= 10**15
    return {
        "wall_ms": round(elapsed_ns / 1_000_000, 3),
        "output_tokens": count if measured else None,
        "eval_ns": duration if measured else None,
    }


def distribution(samples):
    latency = [row["wall_ms"] for row in samples]
    timed = [row for row in samples if row["eval_ns"] is not None]
    rate = None
    if timed:
        rate = round(sum(r["output_tokens"] for r in timed) * 1_000_000_000 / sum(r["eval_ns"] for r in timed), 3)
    return {
        "samples": samples,
        "median_wall_ms": statistics.median(latency),
        "min_wall_ms": min(latency),
        "max_wall_ms": max(latency),
        "reported_tokens_per_second": rate,
        "samples_with_token_counters": len(timed),
    }


def context(fixtures, machine_sample, provider_name):
    fixture_bytes = json.dumps(fixtures, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return {
        "version": 1,
        "provider": provider_name,
        "fixture_sha256": hashlib.sha256(fixture_bytes).hexdigest(),
        "system": platform.system(), "architecture": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "host_ram_bytes": (machine_sample.get("ram") or {}).get("total"),
        "warmup_runs": 0, "repetitions_per_case": 1,
    }
