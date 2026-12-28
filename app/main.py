"""FastAPI entrypoint and /triage endpoint."""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import tickets
from app.agent import run_triage_agent
from app.metrics import summarize_traces
from app.schemas import TriageRequest, TriageTicketResponse

app = FastAPI(title="Enterprise Incident Triage Agent")

STATIC_DIR = Path("static")
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/", include_in_schema=False)
def serve_dashboard():
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/tickets")
def list_tickets():
    return tickets.list_tickets()

@app.get("/metrics")
def get_metrics():
    return summarize_traces(tickets.list_traces())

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
    # Checked first so an unknown ID never costs a model call.
    if payload.customer_id and not tickets.customer_exists(payload.customer_id):
        raise HTTPException(status_code=422, detail=f"Unknown customer_id '{payload.customer_id}'")

    try:
        decision, trace = run_triage_agent(
            raw_input=payload.raw_input,
            customer_id=payload.customer_id
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {str(e)}")

    row = tickets.insert_ticket(payload.raw_input, payload.customer_id, decision, trace)
    return TriageTicketResponse(
        id=row["id"],
        customer_id=row["customer_id"],
        status=row["status"],
        decision=decision
    )

@app.post("/tickets/{ticket_id}/approve")
def approve_ticket(ticket_id: int):
    outcome, row = tickets.approve_ticket(ticket_id)
    if outcome == "not_found":
        raise HTTPException(status_code=404, detail="Ticket not found")
    if outcome == "conflict":
        raise HTTPException(status_code=409, detail="Ticket is already approved")
    return row
