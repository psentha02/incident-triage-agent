# Incident Triage Agent

A FastAPI service that uses Claude with tool calling to triage incident reports. It looks up the customer, checks service health and searches past runbooks, then saves a ticket that waits for human approval.

**Status:** early work in progress. There are no tests or evals yet. See [Known gaps](#known-gaps).

## How it works

1. `POST /triage` receives a raw report and an optional customer ID.
2. Claude investigates with three read-only tools:

   | Tool | What it does |
   |------|--------------|
   | `get_customer_tier` | Returns the account name, tier and SLA in minutes |
   | `check_service_health` | Returns a service's status and last incident summary |
   | `search_runbooks` | Returns the 2 closest runbooks by vector similarity (Voyage `voyage-4` embeddings, pgvector) |

3. Claude returns a structured decision: severity, assigned team, affected services, root cause hypothesis, draft customer response, paging flag and matched runbook IDs.
4. The ticket is saved as `pending_approval`.
5. `POST /tickets/{ticket_id}/approve` marks it `approved`. Nothing is sent to the customer.

The loop stops with an error after 5 model turns.

### Severity rubric

| Severity | When |
|----------|------|
| SEV1 | Outage affecting an enterprise or growth customer, or degraded service for an enterprise customer with an SLA of 30 minutes or less |
| SEV2 | Degraded service for a growth customer, or an outage affecting only free-tier customers |
| SEV3 | Minor bugs, questions, or degraded performance affecting only free-tier customers |

The rubric lives in the system prompt in `app/agent.py`, so the model applies it. Code does not enforce it.

### Services and teams

- **Services:** `auth-service`, `billing-api`, `core-ingest`, `webhook-worker`, `analytics-db`
- **Teams:** `platform-infra`, `auth-security`, `billing`, `core-api`

## Setup

You need Python 3, Docker, an Anthropic API key and a Voyage AI API key.

### 1. Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install voyageai pgvector python-dotenv   # not yet listed in requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
```

| Variable | Purpose |
|----------|---------|
| `ANTHROPIC_API_KEY` | Claude API access |
| `ANTHROPIC_MODEL` | Not read yet. The model is set as `MODEL_NAME` in `app/agent.py` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Used by `docker-compose.yml` to create the database |
| `DATABASE_URL` | `postgresql://USER:PASSWORD@localhost:5433/DB`, matching the three values above |
| `VOYAGE_API_KEY` | Runbook embeddings |

### 3. Start the database and load the schema

```bash
docker compose up -d --wait
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < scripts/schema.sql
```

### 4. Seed data

Runbooks (8 entries, RB-101 to RB-108):

```bash
python scripts/seed_runbooks.py
```

Customers and service health have no seed script yet (`scripts/seed_db.py` is empty). Open a database shell:

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Then add some sample rows:

```sql
INSERT INTO customers (id, name, tier, sla_minutes)
VALUES ('cust_acme', 'Acme Corp', 'enterprise', 30);

INSERT INTO service_health (service_name, status, last_incident_summary)
VALUES ('webhook-worker', 'degraded', 'Delivery queue backlog is growing');
```

### 5. Run

```bash
uvicorn app.main:app --reload
```

Interactive API docs are at http://127.0.0.1:8000/docs.

## Usage

```bash
curl -X POST http://127.0.0.1:8000/triage \
  -H 'Content-Type: application/json' \
  -d '{"customer_id": "cust_acme", "raw_input": "Our webhooks have been delayed for 20 minutes."}'

curl -X POST http://127.0.0.1:8000/tickets/1/approve
```

`GET /health` returns `{"status": "ok"}`. It does not check the database or the APIs.

## Project layout

```
app/
  main.py      FastAPI endpoints and ticket storage
  agent.py     Tool-calling loop and system prompt
  tools.py     Tool definitions and implementations
  schemas.py   Pydantic request, response and decision models
  config.py    Placeholder
  db.py        Placeholder
  models.py    Placeholder
scripts/
  schema.sql         Customer, service health and ticket tables
  seed_runbooks.py   Creates and fills the runbooks table
  seed_db.py         Placeholder
evals/               Empty
```

## Known gaps

- **No authentication.** Anyone who can reach the API can create and approve tickets. Do not expose it publicly.
- Error responses include internal exception text.
- A `customer_id` that is not in the `customers` table makes `/triage` fail when the ticket is saved.
- `affected_services`, `requires_immediate_page` and `matched_runbook_ids` are returned by the API but not saved.
- `scripts/schema.sql` ends with a stray `d`, so `psql` reports a syntax error after creating the tables.
- `requirements.txt` is missing `voyageai`, `pgvector` and `python-dotenv`.
