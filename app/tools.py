"""Read-only functions the LLM can call."""
import os
import json
import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from dotenv import load_dotenv
import voyageai

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
vo = voyageai.Client()

# 1. Tool Schemas passed to the Anthropic API
TOOL_DEFINITIONS = [
    {
        "name": "get_customer_tier",
        "description": "Look up a customer's account name, support tier (enterprise, growth, free), and SLA target in minutes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {
                    "type": "string",
                    "description": "The unique customer ID, e.g., cust_acme"
                }
            },
            "required": ["customer_id"]
        }
    },
    {
        "name": "check_service_health",
        "description": "Check the current operational status (healthy, degraded, outage) and recent incident summary for a backend service.",
        "input_schema": {
            "type": "object",
            "properties": {
                "service_name": {
                    "type": "string",
                    "description": "The service name, e.g., auth-service, billing-api, core-ingest, webhook-worker, analytics-db"
                }
            },
            "required": ["service_name"]
        }
    },
    {
        "name": "search_runbooks",
        "description": "Search historical incident runbooks by symptom description to find matching past root causes and remediation steps.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symptom_query": {
                    "type": "string",
                    "description": "Description of the error symptoms or failure behavior reported by the user"
                }
            },
            "required": ["symptom_query"]
        }
    }
]

# 2. Actual Python functions executed locally
def get_customer_tier(customer_id: str) -> str:
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        row = conn.execute(
            "SELECT id, name, tier, sla_minutes FROM customers WHERE id = %s",
            (customer_id,)
        ).fetchone()
    return json.dumps(row) if row else json.dumps({"error": f"Customer '{customer_id}' not found"})

def check_service_health(service_name: str) -> str:
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        row = conn.execute(
            "SELECT service_name, status, last_incident_summary FROM service_health WHERE service_name = %s",
            (service_name,)
        ).fetchone()
    return json.dumps(row) if row else json.dumps({"error": f"Service '{service_name}' not found"})

def search_runbooks(symptom_query: str) -> str:
    query_emb = vo.embed([symptom_query], model="voyage-4", input_type="query").embeddings[0]
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        register_vector(conn)
        rows = conn.execute(
            """
            SELECT id, service_name, title, remediation,
                   ROUND((1 - (embedding <=> %s::vector))::numeric, 3) AS similarity
            FROM runbooks
            ORDER BY embedding <=> %s::vector
            LIMIT 2;
            """,
            (query_emb, query_emb)
        ).fetchall()
    # Convert Decimal similarity to float for JSON serialization
    for r in rows:
        r["similarity"] = float(r["similarity"])
    return json.dumps(rows)

# 3. Dispatcher used by the agent loop
def execute_tool(name: str, tool_input: dict) -> str:
    if name == "get_customer_tier":
        return get_customer_tier(**tool_input)
    elif name == "check_service_health":
        return check_service_health(**tool_input)
    elif name == "search_runbooks":
        return search_runbooks(**tool_input)
    return json.dumps({"error": f"Unknown tool: {name}"})

