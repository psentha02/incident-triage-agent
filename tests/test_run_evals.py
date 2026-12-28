import json

import evals.run_evals as run_evals
from tests.test_api import DECISION

TRACE = {"latency_ms": 100.0, "cost_usd": 0.02}
CASE = {"id": "TC-01", "description": "d", "customer_id": "cust_acme", "raw_input": "webhooks down",
        "expected_severity": "SEV1", "expected_team": "platform-infra", "expected_runbook_id": "RB-101"}


def test_report_records_expected_values(tmp_path, monkeypatch):
    dataset, report = tmp_path / "cases.json", tmp_path / "report.json"
    dataset.write_text(json.dumps([CASE]))
    monkeypatch.setattr(run_evals, "DATASET_PATH", dataset)
    monkeypatch.setattr(run_evals, "REPORT_PATH", report)
    monkeypatch.setattr(run_evals, "run_triage_agent", lambda **kw: (DECISION, TRACE))

    run_evals.main()

    assert json.loads(report.read_text())["results"][0]["expected"] == {
        "severity": "SEV1", "team": "platform-infra", "runbook_id": "RB-101"}
