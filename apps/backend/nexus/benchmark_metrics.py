"""Local latency and separately reported provider throughput."""
from statistics import median


def sample(document, elapsed_ns):
    if type(elapsed_ns) is not int or elapsed_ns < 0:
        raise ValueError("Invalid elapsed time")

    count = document.get("eval_count")
    duration = document.get("eval_duration")

    valid = (
        type(count) is int
        and 0 < count <= 1048576
        and type(duration) is int
        and 0 < duration <= 10**15
    )

    return {
        "wall_ms": round(elapsed_ns / 1000000, 3),
        "output_tokens": count if valid else None,
        "eval_ns": duration if valid else None,
    }


def distribution(samples):
    if not samples:
        raise ValueError("Missing benchmark samples")

    latency = [row["wall_ms"] for row in samples]
    timed = [
        row for row in samples
        if row["eval_ns"] is not None
    ]

    rate = None

    if timed:
        rate = round(
            sum(row["output_tokens"] for row in timed)
            * 1000000000
            / sum(row["eval_ns"] for row in timed),
            3
        )

    return {
        "samples": samples,
        "median_wall_ms": median(latency),
        "min_wall_ms": min(latency),
        "max_wall_ms": max(latency),
        "reported_tokens_per_second": rate,
        "samples_with_token_counters": len(timed),
    }
