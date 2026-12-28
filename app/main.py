"""FastAPI entrypoint and /triage endpoint."""

import os
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException
from dotenv import load_dotenv

from app.schemas import TriageRequest, TriageTicketResponse
from app.agent import run_triage_agent

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

app = FastAPI(title="Enterprise Incident Triage Agent")

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.post("/triage", response_model=TriageTicketResponse)
def create_triage_ticket(payload: TriageRequest):
    try:
        decision, trace = run_triage_agent(
            raw_input=payload.raw_input,
            customer_id=payload.customer_id
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {str(e)}")

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            INSERT INTO triage_tickets (
                raw_input, customer_id, severity, assigned_team,
                root_cause_hypothesis, draft_response, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, 'pending_approval')
            RETURNING id, customer_id, status
            """,
            (
                payload.raw_input,
                payload.customer_id,
                decision.severity,
                decision.assigned_team,
                decision.root_cause_hypothesis,
                decision.draft_customer_response,
            )
        ).fetchone()
        conn.commit()

    return TriageTicketResponse(
        id=row["id"],
        customer_id=row["customer_id"],
        status=row["status"],
        decision=decision
    )

@app.post("/tickets/{ticket_id}/approve")
def approve_ticket(ticket_id: int):
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            UPDATE triage_tickets
            SET status = 'approved'
            WHERE id = %s
            RETURNING id, status, assigned_team, severity
            """,
            (ticket_id,)
        ).fetchone()
        conn.commit()

    if not row:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return row

