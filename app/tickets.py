"""Ticket storage: all SQL for triage tickets."""
import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.schemas import TriageDecision

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
APPROVED_LIMIT = 20


def _connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def customer_exists(customer_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute("SELECT 1 FROM customers WHERE id = %s", (customer_id,)).fetchone()
    return row is not None


def insert_ticket(raw_input: str, customer_id: str | None,
                  decision: TriageDecision, trace: dict) -> dict:
    with _connect() as conn:
        return conn.execute(
            """
            INSERT INTO triage_tickets (
                raw_input, customer_id, severity, assigned_team,
                root_cause_hypothesis, draft_response, status,
                affected_services, requires_immediate_page, matched_runbook_ids, trace
            )
            VALUES (%s, %s, %s, %s, %s, %s, 'pending_approval', %s, %s, %s, %s)
            RETURNING id, customer_id, status
            """,
            (raw_input, customer_id, decision.severity, decision.assigned_team,
             decision.root_cause_hypothesis, decision.draft_customer_response,
             decision.affected_services, decision.requires_immediate_page,
             decision.matched_runbook_ids, Jsonb(trace)),
        ).fetchone()


def list_tickets() -> list[dict]:
    """Every pending ticket plus the newest approved ones, most urgent first."""
    with _connect() as conn:
        return conn.execute(
            """
            SELECT t.id, t.raw_input, t.customer_id, t.severity, t.assigned_team,
                   t.root_cause_hypothesis, t.draft_response, t.status, t.created_at,
                   t.affected_services, t.requires_immediate_page, t.matched_runbook_ids,
                   t.trace, c.name AS customer_name, c.tier AS customer_tier, c.sla_minutes,
                   EXTRACT(EPOCH FROM (LOCALTIMESTAMP - t.created_at))::int AS age_seconds
            FROM triage_tickets t
            LEFT JOIN customers c ON c.id = t.customer_id
            WHERE t.status = 'pending_approval'
               OR t.id IN (SELECT id FROM triage_tickets WHERE status = 'approved'
                           ORDER BY id DESC LIMIT %s)
            ORDER BY (t.status <> 'pending_approval'), t.severity, t.created_at
            """,
            (APPROVED_LIMIT,),
        ).fetchall()


def approve_ticket(ticket_id: int) -> tuple[str, dict | None]:
    """Approve a pending ticket. Returns 'approved', 'conflict' or 'not_found'."""
    columns = "id, status, assigned_team, severity"
    with _connect() as conn:
        row = conn.execute(
            f"UPDATE triage_tickets SET status = 'approved' "
            f"WHERE id = %s AND status = 'pending_approval' RETURNING {columns}",
            (ticket_id,),
        ).fetchone()
        if row:
            return "approved", row
        row = conn.execute(
            f"SELECT {columns} FROM triage_tickets WHERE id = %s", (ticket_id,)
        ).fetchone()
    return ("conflict", row) if row else ("not_found", None)


def list_traces() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("SELECT trace FROM triage_tickets WHERE trace IS NOT NULL").fetchall()
    return [row["trace"] for row in rows]
