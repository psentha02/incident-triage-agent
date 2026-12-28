"""FastAPI entrypoint and /triage endpoint."""

import os
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException
from dotenv import load_dotenv

import json
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.schemas import TriageRequest, TriageTicketResponse
from app.agent import run_triage_agent

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

app = FastAPI(title="Enterprise Incident Triage Agent")

STATIC_DIR = Path("static")
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/", include_in_schema=False)
def serve_dashboard():
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/tickets")
def list_tickets():
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        rows = conn.execute(
            """
            SELECT id, raw_input, customer_id, severity, assigned_team,
                   root_cause_hypothesis, draft_response, status, created_at
            FROM triage_tickets
            ORDER BY id DESC
            LIMIT 20;
            """
        ).fetchall()
    return rows

@app.get("/evals/report")
def get_eval_report():
    report_path = Path("evals/latest_report.json")
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="No eval report found. Run python -m evals.run_evals first.")
    return json.loads(report_path.read_text())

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

