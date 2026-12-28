# Operations Console Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the dashboard into an operations console where engineers approve tickets with full evidence and a lead monitors accuracy, latency and cost.

**Architecture:** Ticket SQL moves from `app/main.py` into `app/tickets.py`, and live metrics are computed by a pure function in `app/metrics.py`. The frontend stays a single `static/index.html` that reads `/tickets`, `/metrics` and `/evals/report`.

**Tech Stack:** Python 3.13, FastAPI 0.168, psycopg 3, PostgreSQL (docker compose), pytest, plain HTML/CSS/JavaScript.

**Spec:** `docs/superpowers/specs/2026-12-28-dashboard-design.md`

## Global Constraints

- One HTML file, no build step, plain CSS and JavaScript with no external scripts, stylesheets or fonts.
- All ticket and model text is inserted with `textContent`, never `innerHTML`.
- Schema changes use `ADD COLUMN IF NOT EXISTS`; existing rows are kept.
- Tickets without the new fields show `not recorded` and are left out of latency and cost figures.
- Tests fake the database and Claude. No test makes a paid API call.
- Not in scope: editing drafts, rejecting tickets, login, assignment, live push updates.
- Commit locally after each task, format `<type>: <description>`, no attribution lines. Run `/verify` before each code commit. Do not push unless asked.

## Review Focus

1. Report or draft text containing `<img src=x onerror=alert(1)>` must show as literal text (Task 3).
2. Two engineers approving one ticket: the second is told it is already approved (Task 2).
3. Triage fails or the server is down: the typed report stays and an error shows (Task 3).
4. No tickets, no traced tickets or no eval report: an empty state, never `0`, `NaN` or `undefined` (Tasks 1, 3).
5. A `customer_id` that is not in the database is refused before Claude is called (Task 2).

---

### Task 1: Test setup, live metrics and schema

**Files:**
- Create: `requirements-dev.txt`, `tests/conftest.py`, `tests/test_metrics.py`, `app/metrics.py`
- Modify: `scripts/schema.sql` (append), `scripts/seed_db.py` (end of `SCHEMA_SQL`)

**Interfaces:**
- Produces: `summarize_traces(traces: list[dict]) -> dict` with keys `count`, `avg_latency_ms`, `p95_latency_ms`, `avg_cost_usd`, `total_cost_usd`
- Produces: `triage_tickets` columns `affected_services TEXT[]`, `requires_immediate_page BOOLEAN`, `matched_runbook_ids TEXT[]`, `trace JSONB`, all nullable with no default

- [ ] **Step 1: Commit the existing uncommitted dashboard as a baseline**

```bash
git add app/main.py static/index.html evals/latest_report.json
git commit -m "feat: add dashboard and report endpoints"
git add docs && git commit -m "docs: add operations console design and plan"
```

- [ ] **Step 2: Add test tooling**

`requirements-dev.txt` contains `-r requirements.txt`, `pytest>=8,<10`, `httpx2>=2.18,<3`. `tests/conftest.py` sets `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY` and `DATABASE_URL` to dummy values at module top, before any `app` import (the clients are built at import, and `load_dotenv` does not override). Run: `.venv/bin/pip install -r requirements-dev.txt`

- [ ] **Step 3: Write the failing tests**

```python
from app.metrics import summarize_traces

def test_no_traces_gives_nulls():
    assert summarize_traces([]) == {"count": 0, "avg_latency_ms": None,
        "p95_latency_ms": None, "avg_cost_usd": None, "total_cost_usd": None}

def test_summary_uses_nearest_rank_p95():
    traces = [{"latency_ms": i * 100, "cost_usd": 0.01} for i in range(1, 11)]
    assert summarize_traces(traces) == {"count": 10, "avg_latency_ms": 550.0,
        "p95_latency_ms": 1000, "avg_cost_usd": 0.01, "total_cost_usd": 0.1}
```

- [ ] **Step 4: Run and confirm failure**

Run: `.venv/bin/python -m pytest tests/test_metrics.py -v`
Expected: FAIL, `No module named 'app.metrics'`

- [ ] **Step 5: Implement `summarize_traces` in `app/metrics.py`**

p95 is the value at sorted index `ceil(0.95 * n) - 1`. Round latency to 1 decimal and cost to 5.

- [ ] **Step 6: Add the four `ALTER TABLE triage_tickets ADD COLUMN IF NOT EXISTS` statements to both schema files**

- [ ] **Step 7: Verify tests and migration**

Run: `.venv/bin/python -m pytest -v` (expected: 2 passed), then `docker compose up -d --wait && .venv/bin/python scripts/seed_db.py` twice (expected: success both times).

- [ ] **Step 8: Commit** as `feat: add live metrics and ticket evidence columns`

---

### Task 2: Ticket storage and API

**Files:**
- Create: `app/tickets.py`, `tests/test_api.py`, `tests/test_run_evals.py`
- Modify: `app/main.py`, `evals/run_evals.py` (the `results.append` block)

**Interfaces:**
- Consumes: `summarize_traces`, the four columns
- Produces, in `app/tickets.py`:
  - `customer_exists(customer_id: str) -> bool`
  - `insert_ticket(raw_input: str, customer_id: str | None, decision: TriageDecision, trace: dict) -> dict` (`id`, `customer_id`, `status`)
  - `list_tickets() -> list[dict]`
  - `approve_ticket(ticket_id: int) -> tuple[str, dict | None]`, first item `"approved"`, `"conflict"` or `"not_found"`
  - `list_traces() -> list[dict]`
- Produces, for the frontend:
  - `GET /tickets`: the existing fields plus `affected_services`, `requires_immediate_page`, `matched_runbook_ids`, `trace`, `customer_name`, `customer_tier`, `sla_minutes`, `age_seconds`
  - `GET /metrics`: the `summarize_traces` dict
  - Each eval result gains `expected: {severity, team, runbook_id}`

- [ ] **Step 1: Write the failing tests** (`monkeypatch` on `app.main.tickets` and `app.main.run_triage_agent`, using `TestClient`)

| Test | Setup | Assert |
|------|-------|--------|
| `test_triage_saves_evidence_and_trace` | fake agent returns a decision and trace | 200; `insert_ticket` received that decision and trace |
| `test_unknown_customer_is_refused_before_agent` | `customer_exists` returns False | 422; detail `Unknown customer_id 'cust_nope'`; agent not called |
| `test_approve` | `("approved", row)` | 200; body equals row |
| `test_approve_twice_conflicts` | `("conflict", row)` | 409; detail `Ticket is already approved` |
| `test_approve_missing` | `("not_found", None)` | 404; detail `Ticket not found` |
| `test_metrics` | `list_traces` returns one trace | 200; `count == 1` |

In `test_run_evals.py`, point `DATASET_PATH` and `REPORT_PATH` at `tmp_path`, fake the agent with one case, call `main()`, and assert `results[0]["expected"] == {"severity": "SEV1", "team": "platform-infra", "runbook_id": "RB-101"}`.

- [ ] **Step 2: Run and confirm failure**

Run: `.venv/bin/python -m pytest tests/test_api.py tests/test_run_evals.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `app/tickets.py` with the signatures above**

`list_tickets` returns every `pending_approval` ticket plus the 20 newest `approved`, left-joined to `customers`, ordered by `(status <> 'pending_approval'), severity, created_at`; `age_seconds` is `EXTRACT(EPOCH FROM (LOCALTIMESTAMP - created_at))::int`. `approve_ticket` updates only `WHERE status = 'pending_approval'`, then reads the row to tell conflict from not found. `list_traces` skips null traces. `trace` is written with `psycopg.types.json.Jsonb`.

- [ ] **Step 4: Rewire `app/main.py` to call `tickets.*`, add `GET /metrics`, and add `expected` in `run_evals.py`**

Check the customer only when `customer_id` is given.

- [ ] **Step 5: Run all tests**

Run: `.venv/bin/python -m pytest -v`
Expected: all pass

- [ ] **Step 6: Check the SQL against the real database** (the fakes do not cover it)

Run `.venv/bin/uvicorn app.main:app --port 8000`. Insert two tickets with `psql`: one with all new columns set, one with them null. Expected: `curl /tickets` returns both with the listed fields; `curl /metrics` shows `count` 1; approving one ticket twice returns 200 then 409.

- [ ] **Step 7: Commit** as `feat: persist ticket evidence and expose live metrics`

---

### Task 3: Console frontend and README

**Files:**
- Modify: `static/index.html` (rewrite), `README.md`
- Test: `tests/test_dashboard.py`

**Interfaces:**
- Consumes: the Task 2 endpoints, plus `POST /triage` and `POST /tickets/{id}/approve`

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path

HTML = Path("static/index.html").read_text()

def test_no_html_injection_or_external_assets():
    for banned in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write",
                   "<script src", "<link", "http://", "https://"):
        assert banned not in HTML
```

- [ ] **Step 2: Run and confirm failure**

Run: `.venv/bin/python -m pytest tests/test_dashboard.py -v`
Expected: FAIL on `innerHTML`

- [ ] **Step 3: Rewrite the page**

- Header with two views, **Queue** and **AI Performance**, and a **New incident** button that opens the submit form (the current customer options).
- Queue: list left, detail right, stacked below 800px. Rows show severity, `PAGE` if paging, `#id`, customer name or `Unknown customer`, and age (`4m`, `3h`, `2d`).
- Detail: tier and SLA, report, affected services, runbook IDs (`none matched` for an empty list, `not recorded` for null), root cause, draft, **Approve & Route** for pending tickets only.
- Severity is shown by label as well as colour.
- Refresh every 15 seconds; keep the selection by ticket id and the detail's scroll position.
- Submit: disable the button while running; clear the input only on success. On failure show the response `detail` (a string, or a list of validation errors).
- Approve: disable while running; on 409 show the message and reload.
- Any failed load shows an error banner and keeps the last data.
- AI Performance has two headed sections, **Live tickets** (`/metrics`) and **Evals** (`/evals/report`). Latency as `6.4s`, cost as `$0.0258`, null as `—`. Cases list failures first, each with expected against actual severity, team and runbooks; `not recorded` if `expected` is absent. A 404 shows `No eval report found. Run python -m evals.run_evals.`
- Empty queue shows `No tickets yet.`

- [ ] **Step 4: Run all tests**

Run: `.venv/bin/python -m pytest -v`
Expected: all pass

- [ ] **Step 5: Check in the browser** (uses the Task 2 test rows)

| Do | Expect |
|----|--------|
| Set a ticket's report to `<img src=x onerror=alert(1)>` | Literal text, no dialog |
| Empty the tickets table | `No tickets yet.` and `—` for live figures |
| Stop the server, then submit a report | Error shown, text kept |
| Approve a ticket already approved with `curl` | Already-approved message |
| Narrow the window to 400px | No horizontal scrolling |

- [ ] **Step 6: Update `README.md`**: the console at `/`, `/metrics`, the 409 and 422 responses, `pip install -r requirements-dev.txt` with `python -m pytest`, rerunning `seed_db.py` to add the columns, the `tests/` and `static/` layout, and remove the "not saved" and "no unit tests" statements.

- [ ] **Step 7: Commit** as `feat: rebuild dashboard as an operations console`
