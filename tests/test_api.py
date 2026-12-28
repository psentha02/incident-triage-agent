import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.schemas import TriageDecision

DECISION = TriageDecision(
    severity="SEV1", assigned_team="platform-infra", affected_services=["webhook-worker"],
    root_cause_hypothesis="Backlog", draft_customer_response="Sorry",
    requires_immediate_page=True, matched_runbook_ids=["RB-101"],
)
TRACE = {"latency_ms": 100.0, "cost_usd": 0.02}
ROW = {"id": 7, "status": "approved", "assigned_team": "platform-infra", "severity": "SEV1"}


@pytest.fixture
def client():
    return TestClient(main.app)


def test_triage_saves_evidence_and_trace(client, monkeypatch):
    saved = []
    monkeypatch.setattr(main, "run_triage_agent", lambda **kw: (DECISION, TRACE))
    monkeypatch.setattr(main.tickets, "customer_exists", lambda cid: True)
    monkeypatch.setattr(main.tickets, "insert_ticket", lambda *a: saved.append(a) or
                        {"id": 7, "customer_id": "cust_acme", "status": "pending_approval"})

    res = client.post("/triage", json={"raw_input": "webhooks down", "customer_id": "cust_acme"})

    assert res.status_code == 200
    assert saved == [("webhooks down", "cust_acme", DECISION, TRACE)]


def test_unknown_customer_is_refused_before_agent(client, monkeypatch):
    called = []
    monkeypatch.setattr(main, "run_triage_agent", lambda **kw: called.append(kw))
    monkeypatch.setattr(main.tickets, "customer_exists", lambda cid: False)

    res = client.post("/triage", json={"raw_input": "webhooks down", "customer_id": "cust_nope"})

    assert res.status_code == 422
    assert res.json()["detail"] == "Unknown customer_id 'cust_nope'"
    assert called == []


@pytest.mark.parametrize("outcome,row,code,body", [
    ("approved", ROW, 200, ROW),
    ("conflict", ROW, 409, {"detail": "Ticket is already approved"}),
    ("not_found", None, 404, {"detail": "Ticket not found"}),
])
def test_approve(client, monkeypatch, outcome, row, code, body):
    monkeypatch.setattr(main.tickets, "approve_ticket", lambda i: (outcome, row))

    res = client.post("/tickets/7/approve")

    assert (res.status_code, res.json()) == (code, body)


def test_metrics(client, monkeypatch):
    monkeypatch.setattr(main.tickets, "list_traces", lambda: [TRACE])

    res = client.get("/metrics")

    assert res.status_code == 200
    assert res.json()["count"] == 1


def test_empty_customer_id_means_unknown_customer(client, monkeypatch):
    saved = []
    monkeypatch.setattr(main, "run_triage_agent", lambda **kw: (DECISION, TRACE))
    monkeypatch.setattr(main.tickets, "insert_ticket", lambda *a: saved.append(a) or
                        {"id": 7, "customer_id": None, "status": "pending_approval"})

    res = client.post("/triage", json={"raw_input": "webhooks down", "customer_id": ""})

    assert res.status_code == 200
    assert saved[0][1] is None
