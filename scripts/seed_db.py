"""Populate mock service status, customer tiers and incidents."""
# scripts/seed_db.py
import os
import psycopg
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL") # e.g., postgresql://postgres:postgres@localhost:5432/triage

SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS customers (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    tier VARCHAR(20) NOT NULL,
    sla_minutes INT NOT NULL
);

CREATE TABLE IF NOT EXISTS service_health (
    service_name VARCHAR(50) PRIMARY KEY,
    status VARCHAR(20) NOT NULL,
    last_incident_summary TEXT,
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS triage_tickets (
    id SERIAL PRIMARY KEY,
    raw_input TEXT NOT NULL,
    customer_id VARCHAR(50) REFERENCES customers(id),
    severity VARCHAR(10),
    assigned_team VARCHAR(50),
    root_cause_hypothesis TEXT,
    draft_response TEXT,
    status VARCHAR(20) DEFAULT 'pending_approval',
    created_at TIMESTAMP DEFAULT NOW()
);

ALTER TABLE triage_tickets ADD COLUMN IF NOT EXISTS affected_services TEXT[];
ALTER TABLE triage_tickets ADD COLUMN IF NOT EXISTS requires_immediate_page BOOLEAN;
ALTER TABLE triage_tickets ADD COLUMN IF NOT EXISTS matched_runbook_ids TEXT[];
ALTER TABLE triage_tickets ADD COLUMN IF NOT EXISTS trace JSONB;
"""

SEED_SQL = """
INSERT INTO customers (id, name, tier, sla_minutes) VALUES
    ('cust_acme', 'Acme Corp', 'enterprise', 15),
    ('cust_globex', 'Globex Inc', 'enterprise', 30),
    ('cust_initech', 'Initech', 'growth', 120),
    ('cust_stark', 'Stark Industries', 'enterprise', 15),
    ('cust_hobby', 'Solo Dev App', 'free', 1440)
ON CONFLICT (id) DO NOTHING;

INSERT INTO service_health (service_name, status, last_incident_summary) VALUES
    ('auth-service', 'degraded', 'Elevated 401 latency on OAuth token refresh since 14:00 UTC'),
    ('billing-api', 'healthy', 'No recent incidents'),
    ('core-ingest', 'healthy', 'Routine deployment completed 2 hours ago'),
    ('webhook-worker', 'outage', 'Queue backlog exceeding 50k events; retries failing'),
    ('analytics-db', 'healthy', 'No recent incidents')
ON CONFLICT (service_name) DO NOTHING;
"""

def main():
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
            cur.execute(SEED_SQL)
        conn.commit()
    print("Tables created and seed data inserted successfully.")

if __name__ == "__main__":
    main()
