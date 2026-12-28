"""Core LLM tool-calling loop."""
import os

import anthropic
from dotenv import load_dotenv

from app.schemas import TriageDecision
from app.tools import TOOL_DEFINITIONS, execute_tool

load_dotenv()

client = anthropic.Anthropic()  # Automatically reads ANTHROPIC_API_KEY from .env
DEFAULT_MODEL = "claude-sonnet-5-5"
MODEL_NAME = os.getenv("ANTHROPIC_MODEL") or DEFAULT_MODEL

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


SEVERITY RUBRIC (Strictly follow this):
- SEV1: Any service with status 'outage' affecting a paying customer (enterprise or growth), OR any 'degraded' service affecting an 'enterprise' customer whose SLA is <= 30 minutes.
- SEV2: Any 'degraded' service affecting a 'growth' customer, OR an 'outage' affecting only 'free' tier customers.
- SEV3: Minor bugs, questions, or 'degraded' performance affecting only 'free' tier customers."""


def run_triage_agent(raw_input: str, customer_id: str | None = None, max_turns: int = 5) -> TriageDecision:
    user_prompt = f"Customer ID: {customer_id or 'Unknown'}\n\nIncident Report:\n{raw_input}"
    messages = [{"role": "user", "content": user_prompt}]

    for _ in range(max_turns):
        response = client.messages.parse(
            model=MODEL_NAME,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=TOOL_DEFINITIONS,
            messages=messages,
            output_format=TriageDecision,
        )

        # Once Claude finishes calling tools, parsed_output contains your validated TriageDecision
        if response.stop_reason != "tool_use":
            return response.parsed_output

        # Append Claude's assistant message (preserving thinking + tool_use blocks intact)
        messages.append({"role": "assistant", "content": response.content})

        # Execute every requested tool and collect results
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                result_str = execute_tool(block.name, block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result_str,
                })

        messages.append({"role": "user", "content": tool_results})

    raise RuntimeError("Agent exceeded max_turns without reaching a final triage decision.")

