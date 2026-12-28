"""Live latency and cost figures computed from stored run traces."""
import math


def summarize_traces(traces: list[dict]) -> dict:
    count = len(traces)
    if count == 0:
        return {"count": 0, "avg_latency_ms": None, "p95_latency_ms": None,
                "avg_cost_usd": None, "total_cost_usd": None}

    latencies = sorted(t["latency_ms"] for t in traces)
    total_cost = sum(t["cost_usd"] for t in traces)
    return {
        "count": count,
        "avg_latency_ms": round(sum(latencies) / count, 1),
        "p95_latency_ms": round(latencies[math.ceil(0.95 * count) - 1], 1),
        "avg_cost_usd": round(total_cost / count, 5),
        "total_cost_usd": round(total_cost, 5),
    }
