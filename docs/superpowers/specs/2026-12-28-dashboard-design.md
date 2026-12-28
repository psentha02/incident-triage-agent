# Operations console: design

## Intent

An internal console for two users:

- **Tier-2 support and on-call engineers** triage and approve tickets.
- **The forward deployed engineer or engineering lead** monitors AI accuracy, latency and cost.

## Goals and non-goals

- An engineer can see which ticket is most urgent and has the evidence to approve it on one screen.
- The lead can see live latency and cost, and eval accuracy with its failed cases.
- A failure is always visible and never loses typed input.

Not included: editing drafts, rejecting tickets, login, assignment, live push updates.

## Approaches

| Approach | Trade-off |
|----------|-----------|
| A. Restyle the frontend only | Quickest, but runbooks, paging flag and live cost stay unavailable |
| **B. Console plus a small backend change (chosen)** | Serves both users, at the cost of new database columns |
| C. React app | Easier to extend, but adds a build step that two screens do not need |

## Queue view

- List on the left, selected ticket on the right.
- Order: pending before approved, then SEV1 to SEV3, then oldest first.
- Each row shows severity, paging flag, ticket number, customer and age.
- The detail shows customer tier and SLA, the report, affected services, matched runbook IDs, root cause and draft response, with **Approve & Route**.
- Shows all pending tickets and the 20 latest approved ones. Refreshes every 15 seconds without moving the selection.
- A "New incident" button opens the submit form.

## AI Performance view

- **Live tickets:** count, average and p95 latency, average and total cost.
- **Evals:** pass rate, severity, team and runbook accuracy, latency and cost, then each case with failures first and expected against actual.
- The two are labelled separately, because live tickets have no known correct answer.

## Backend changes

- Add to `triage_tickets`: `affected_services`, `requires_immediate_page`, `matched_runbook_ids` and `trace`. Use `ADD COLUMN IF NOT EXISTS` in both `scripts/schema.sql` and `scripts/seed_db.py`, so existing databases keep their rows.
- `/triage` saves those fields.
- `/tickets` also returns them, plus customer name, tier, SLA and ticket age.
- New `/metrics` returns the live latency and cost figures.
- Approving a ticket that is already approved returns a conflict.

## Constraints and builder decisions

- One HTML file, no build step, plain CSS and JavaScript with no external scripts.
- All ticket and model text is inserted as text, never as HTML.
- Tickets created before this change show "not recorded" for the new fields and are left out of latency and cost figures.
- Tests cover the new API behaviour with the database and Claude faked.
