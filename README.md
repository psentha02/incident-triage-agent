# Incident Triage Agent

A FastAPI service that uses Claude with tool calling to triage incident reports. It looks up the customer, checks service health and searches past runbooks, then saves a ticket that waits for human approval.

**Status:** early work in progress. There is a 10-case eval set and a small unit test suite. See [Known gaps](#known-gaps).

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
5. `POST /tickets/{ticket_id}/approve` marks it `approved`. Nothing is sent to the customer. Approving twice returns 409.

A `customer_id` that is not in the database is refused with 422 before Claude is called.

The loop stops with an error after 5 model turns.

Each run also produces a trace: model, turns, latency, input and output tokens, estimated cost and tools called. It is saved with the ticket and included in the eval report. Cost uses the per-token rates set in `app/agent.py`.

### Routing and severity

The agent first picks a primary service from the symptom the user sees:

| Symptom | Primary service | Team |
|---------|-----------------|------|
| Invoices, payments, Stripe sync, subscription tiers | `billing-api` | `billing` |
| Customer webhook delivery | `webhook-worker` | `platform-infra` |
| Login, OAuth, tokens, SSO | `auth-service` | `auth-security` |
| API ingestion, payloads, rate limits | `core-ingest` | `core-api` |

Severity is then judged against that service:

| Severity | When |
|----------|------|
| SEV1 | Outage affecting an enterprise or growth customer; degraded service for an enterprise customer with an SLA of 30 minutes or less; or an enterprise customer completely blocked from core functionality |
| SEV2 | Degraded service for a growth customer; an outage affecting only free-tier customers; or an outage where the customer is unknown |
| SEV3 | Healthy service (isolated config or sync issue), or minor bugs or degraded performance affecting only free-tier customers |

These rules live in the system prompt in `app/agent.py`, so the model applies them. Code does not enforce them.

### Services and teams

- **Services:** `auth-service`, `billing-api`, `core-ingest`, `webhook-worker`, `analytics-db`
- **Teams:** `platform-infra`, `auth-security`, `billing`, `core-api`

## Quick start with Docker

You need Docker, an Anthropic API key and a Voyage AI API key.

```bash
cp .env.example .env    # then fill in the values
docker compose up -d --build --wait
docker compose exec api python scripts/seed_db.py
docker compose exec api python scripts/seed_runbooks.py
```

Open http://127.0.0.1:8000/.

- Set `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` to any values. Use only letters and numbers in the password, because it goes into a connection URL.
- Compose sets `DATABASE_URL` for the API container, so the value in `.env` is only used when running outside Docker.
- The code is copied into the image. After changing it, run `docker compose up -d --build`.
- The API and database listen on your machine only.

## Local development

To run the API outside Docker you need Python 3.12 or later (the image uses 3.13).

### 1. Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
```

| Variable | Purpose |
|----------|---------|
| `ANTHROPIC_API_KEY` | Claude API access |
| `ANTHROPIC_MODEL` | Claude model to use. Defaults to `claude-sonnet-5-5` if empty |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Used by `docker-compose.yml` to create the database |
| `DATABASE_URL` | `postgresql://USER:PASSWORD@localhost:5433/DB`, matching the three values above |
| `VOYAGE_API_KEY` | Runbook embeddings |

### 3. Start the database

```bash
docker compose up -d --wait db
```

### 4. Seed data

```bash
python scripts/seed_db.py         # creates the tables, adds 5 sample customers and 5 service statuses
python scripts/seed_runbooks.py   # creates the runbooks table, adds RB-101 to RB-108
```

`seed_db.py` does not overwrite rows that already exist. Run it again after updating, to add new columns to an existing database.

### 5. Run

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/ for the operations console, or http://127.0.0.1:8000/docs for the API docs.

- **Queue:** pending tickets, most urgent first, with the evidence for each and an approve button.
- **AI Performance:** latency and cost of real runs, and accuracy from the last eval run. Expected values appear for reports made by the current `run_evals.py`.

## Usage

```bash
curl -X POST http://127.0.0.1:8000/triage \
  -H 'Content-Type: application/json' \
  -d '{"customer_id": "cust_acme", "raw_input": "Our webhooks have been delayed for 20 minutes."}'

curl -X POST http://127.0.0.1:8000/tickets/1/approve
```

`GET /tickets` lists the queue and `GET /metrics` returns live latency and cost.

`GET /health` returns `{"status": "ok"}`. It does not check the database or the APIs.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The tests fake the database and Claude, so they are free to run.

## Evals

With the database running and seeded, and from the repository root:

```bash
python -m evals.run_evals
```

This runs the cases in `evals/golden_dataset.json` against the live APIs, so it costs money. A case passes when severity, team and expected runbook all match. The run prints a summary and overwrites `evals/latest_report.json`.

## Project layout

```
app/
  main.py      FastAPI endpoints
  tickets.py   Ticket SQL
  metrics.py   Live latency and cost figures
  agent.py     Tool-calling loop and system prompt
  tools.py     Tool definitions and implementations
  schemas.py   Pydantic request, response and decision models
  config.py    Placeholder
  db.py        Placeholder
  models.py    Placeholder
Dockerfile     API image
docker-compose.yml   Database and API services
static/
  index.html   Operations console
tests/         Unit tests
scripts/
  schema.sql         Table definitions (also embedded in seed_db.py)
  seed_runbooks.py   Creates and fills the runbooks table
  seed_db.py         Creates the tables and adds sample customers and service health
evals/
  golden_dataset.json  Test cases with expected results
  run_evals.py         Eval runner
  latest_report.json   Results of the last run
```

## Known gaps

- **No authentication.** Anyone who can reach the API can create and approve tickets. Do not expose it publicly.
- Error responses include internal exception text.
- The table definitions are duplicated in `scripts/schema.sql` and `scripts/seed_db.py`.
