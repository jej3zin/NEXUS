import pytest

from nexus.benchmark_metrics import sample, distribution


def test_latency_and_weighted_throughput():
    first = sample(
        {"eval_count": 20, "eval_duration": 2000000000},
        2500000000
    )
    second = sample(
        {"eval_count": 40, "eval_duration": 1000000000},
        1500000000
    )

    result = distribution([first, second])

    assert result["median_wall_ms"] == 2000
    assert result["min_wall_ms"] == 1500
    assert result["max_wall_ms"] == 2500
    assert result["reported_tokens_per_second"] == 20


@pytest.mark.parametrize("document", [
    {},
    {"eval_count": True, "eval_duration": 1},
    {"eval_count": -1, "eval_duration": 1},
    {"eval_count": 20, "eval_duration": 0},
    {"eval_count": 20, "eval_duration": "100"},
])
def test_invalid_counters_never_invent_throughput(document):
    result = distribution([sample(document, 1000000)])
    assert result["median_wall_ms"] == 1
    assert result["reported_tokens_per_second"] is None
    assert result["samples_with_token_counters"] == 0


def test_empty_distribution_rejected():
    with pytest.raises(ValueError):
        distribution([])
