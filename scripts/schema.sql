CREATE EXTENSION IF NOT EXISTS vector;
-- Core tables for Week 1 (add embeddings column in Week 2)
CREATE TABLE customers (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    tier VARCHAR(20) NOT NULL, -- 'enterprise', 'growth', 'free'
    sla_minutes INT NOT NULL
);

CREATE TABLE service_health (
    service_name VARCHAR(50) PRIMARY KEY,
    status VARCHAR(20) NOT NULL, -- 'healthy', 'degraded', 'outage'
    last_incident_summary TEXT,
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE triage_tickets (
    id SERIAL PRIMARY KEY,
    raw_input TEXT NOT NULL,
    customer_id VARCHAR(50) REFERENCES customers(id),
    severity VARCHAR(10),        -- 'SEV1', 'SEV2', 'SEV3'
    assigned_team VARCHAR(50),
    root_cause_hypothesis TEXT,
    draft_response TEXT,
    status VARCHAR(20) DEFAULT 'pending_approval',
    created_at TIMESTAMP DEFAULT NOW()
);
d