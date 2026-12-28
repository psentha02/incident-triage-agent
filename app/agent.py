"""Core LLM tool-calling loop."""
import os
import time

import anthropic
from dotenv import load_dotenv

from app.schemas import TriageDecision
from app.tools import TOOL_DEFINITIONS, execute_tool

load_dotenv()

client = anthropic.Anthropic()  # Automatically reads ANTHROPIC_API_KEY from .env
DEFAULT_MODEL = "claude-sonnet-5-5"
MODEL_NAME = os.getenv("ANTHROPIC_MODEL") or DEFAULT_MODEL

INPUT_COST_PER_TOKEN = 3.00 / 1_000_000
OUTPUT_COST_PER_TOKEN = 15.00 / 1_000_000

SYSTEM_PROMPT = """You are an Enterprise Incident Triage Agent.

INVESTIGATION RULES:
1. Always call get_customer_tier if a customer_id is provided.
2. Always call check_service_health for any relevant services from this exact list:
   - auth-service (login, OAuth, tokens, 401/403 errors)
   - billing-api (invoices, payments, subscriptions)
   - core-ingest (API requests, data uploads, ingestion)
   - webhook-worker (webhooks, event delivery, async queues)
   - analytics-db (dashboards, reporting, queries)
3. Always call search_runbooks with the core error symptoms to retrieve past remediation steps and cite matching runbook IDs in matched_runbook_ids.

ROUTING & PRIMARY SERVICE RULE:
- Determine the primary service based on the user-facing symptom domain first:
  * Invoices, payments, Stripe sync, or subscription tiers -> primary service is `billing-api` (route to `billing`), even if internal webhooks are mentioned in a runbook.
  * Direct customer webhook delivery endpoints -> primary service is `webhook-worker` (route to `platform-infra`).
  * Login, OAuth, tokens, or SSO -> primary service is `auth-service` (route to `auth-security`).
  * API ingestion, payloads, or rate limits -> primary service is `core-ingest` (route to `core-api`).

SEVERITY RUBRIC (Evaluate strictly against the customer's PRIMARY service):
- SEV1: Primary service has status 'outage' affecting a paying customer (enterprise or growth), OR primary service is 'degraded' affecting an 'enterprise' customer whose SLA is <= 30 minutes, OR an enterprise customer is completely blocked from core functionality.
- SEV2: Primary service is 'degraded' affecting a 'growth' customer, OR primary service has an 'outage' affecting only 'free' tier customers, OR primary service has an 'outage' where customer_id is unknown.
- SEV3: Primary service is 'healthy' (isolated config/sync issue), OR minor bugs/degraded performance affecting only 'free' tier customers."""

def run_triage_agent(raw_input: str, customer_id: str | None = None, max_turns: int = 5) -> tuple[TriageDecision, dict]:
    start_time = time.perf_counter()
    total_input_tokens = 0
    total_output_tokens = 0
    tools_called = []
    
    user_prompt = f"Customer ID: {customer_id or 'Unknown'}\n\nIncident Report:\n{raw_input}"
    messages = [{"role": "user", "content": user_prompt}]

    for turn in range(1, max_turns + 1):
        response = client.messages.parse(
            model=MODEL_NAME,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=TOOL_DEFINITIONS,
            messages=messages,
            output_format=TriageDecision,
        )

        total_input_tokens += response.usage.input_tokens
        total_output_tokens += response.usage.output_tokens

        # Once Claude finishes calling tools, parsed_output contains your validated TriageDecision
        if response.stop_reason != "tool_use":
            latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
            cost_usd = round(
                (total_input_tokens * INPUT_COST_PER_TOKEN)
                + (total_output_tokens * OUTPUT_COST_PER_TOKEN),
                5,
            )
            trace = {
                "model": MODEL_NAME,
                "turns": turn,
                "latency_ms": latency_ms,
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
                "cost_usd": cost_usd,
                "tools_called": tools_called,
            }
            return response.parsed_output, trace

        # Append Claude's assistant message (preserving thinking + tool_use blocks intact)
        messages.append({"role": "assistant", "content": response.content})

        # Execute every requested tool and collect results
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                tools_called.append(block.name)
                result_str = execute_tool(block.name, block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result_str,
                })

        messages.append({"role": "user", "content": tool_results})

    raise RuntimeError("Agent exceeded max_turns without reaching a final triage decision.")

