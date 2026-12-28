from app.metrics import summarize_traces


def test_no_traces_gives_nulls():
    assert summarize_traces([]) == {"count": 0, "avg_latency_ms": None,
        "p95_latency_ms": None, "avg_cost_usd": None, "total_cost_usd": None}


def test_summary_uses_nearest_rank_p95():
    traces = [{"latency_ms": i * 100, "cost_usd": 0.01} for i in range(1, 11)]
    assert summarize_traces(traces) == {"count": 10, "avg_latency_ms": 550.0,
        "p95_latency_ms": 1000, "avg_cost_usd": 0.01, "total_cost_usd": 0.1}
