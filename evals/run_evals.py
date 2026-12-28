import json
import statistics
from pathlib import Path
from app.agent import run_triage_agent

DATASET_PATH = Path("evals/golden_dataset.json")
REPORT_PATH = Path("evals/latest_report.json")

def main():
    cases = json.loads(DATASET_PATH.read_text())
    results = []

    print(f"Running {len(cases)} golden evaluation cases...\n")

    for case in cases:
        decision, trace = run_triage_agent(
            raw_input=case["raw_input"],
            customer_id=case["customer_id"],
        )

        sev_ok = decision.severity == case["expected_severity"]
        team_ok = decision.assigned_team == case["expected_team"]
        rb_ok = case["expected_runbook_id"] in decision.matched_runbook_ids
        passed = sev_ok and team_ok and rb_ok

        status_icon = "PASS" if passed else "FAIL"
        print(
            f"[{status_icon}] {case['id']} ({trace['latency_ms']}ms | ${trace['cost_usd']:.4f}) -> "
            f"Sev: {decision.severity} (exp {case['expected_severity']}) | "
            f"Team: {decision.assigned_team} (exp {case['expected_team']}) | "
            f"RBs: {decision.matched_runbook_ids} (exp {case['expected_runbook_id']})"
        )

        results.append({
            "id": case["id"],
            "description": case["description"],
            "passed": passed,
            "checks": {
                "severity_match": sev_ok,
                "team_match": team_ok,
                "runbook_match": rb_ok,
            },
            "expected": {
                "severity": case["expected_severity"],
                "team": case["expected_team"],
                "runbook_id": case["expected_runbook_id"],
            },
            "actual": decision.model_dump(),
            "trace": trace,
        })

    latencies = [r["trace"]["latency_ms"] for r in results]
    costs = [r["trace"]["cost_usd"] for r in results]
    pass_count = sum(1 for r in results if r["passed"])

    summary = {
        "total_cases": len(results),
        "passed_cases": pass_count,
        "pass_rate_pct": round((pass_count / len(results)) * 100, 1),
        "severity_accuracy_pct": round(
            (sum(1 for r in results if r["checks"]["severity_match"]) / len(results)) * 100, 1
        ),
        "team_accuracy_pct": round(
            (sum(1 for r in results if r["checks"]["team_match"]) / len(results)) * 100, 1
        ),
        "runbook_recall_pct": round(
            (sum(1 for r in results if r["checks"]["runbook_match"]) / len(results)) * 100, 1
        ),
        "avg_latency_ms": round(statistics.mean(latencies), 1),
        "p95_latency_ms": round(sorted(latencies)[int(len(latencies) * 0.95) - 1], 1),
        "avg_cost_usd": round(statistics.mean(costs), 5),
        "total_eval_cost_usd": round(sum(costs), 4),
        "results": results,
    }

    REPORT_PATH.write_text(json.dumps(summary, indent=2))

    print("\n=== EVAL SUMMARY ===")
    print(f"Overall Pass Rate:  {summary['pass_rate_pct']}% ({pass_count}/{len(results)})")
    print(f"Severity Accuracy:  {summary['severity_accuracy_pct']}%")
    print(f"Team Routing Acc:   {summary['team_accuracy_pct']}%")
    print(f"Runbook Recall:     {summary['runbook_recall_pct']}%")
    print(f"Avg / P95 Latency:  {summary['avg_latency_ms']}ms / {summary['p95_latency_ms']}ms")
    print(f"Total Eval Cost:    ${summary['total_eval_cost_usd']}")
    print(f"\nSaved full report to {REPORT_PATH}")

if __name__ == "__main__":
    main()
