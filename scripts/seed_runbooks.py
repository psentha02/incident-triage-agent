import os
import psycopg
import voyageai
from pgvector.psycopg import register_vector
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
vo = voyageai.Client()  # Automatically reads VOYAGE_API_KEY from .env

RUNBOOKS = [
    {
        "id": "RB-101",
        "service_name": "webhook-worker",
        "title": "RabbitMQ / SQS Webhook Consumer Backlog & Retry Storm",
        "symptoms": "Webhooks failing, delayed event delivery, queue backlog exceeding threshold, HTTP 429/502 retry storms from downstream customer endpoints.",
        "remediation": "1. Pause dead-letter retry worker to stop cascading timeouts. 2. Scale webhook-worker pods from 4 to 12. 3. Isolate slow customer endpoint URLs into quarantine queue."
    },
    {
        "id": "RB-102",
        "service_name": "auth-service",
        "title": "OAuth Token Refresh Latency & Intermittent 401 Errors",
        "symptoms": "Users getting logged out unexpectedly, elevated 401 Unauthorized errors on /oauth/token, Redis session cache miss spike.",
        "remediation": "1. Check Redis primary cluster CPU and eviction rate. 2. Increase connection pool size on auth-service DB replica. 3. Flush stale JWKS cache keys if key rotation occurred."
    },
    {
        "id": "RB-103",
        "service_name": "billing-api",
        "title": "Stripe Webhook Signature Mismatch & Invoice Sync Delay",
        "symptoms": "Paid invoices still showing pending, Stripe webhook failures, subscription tier not updating after checkout.",
        "remediation": "1. Verify STRIPE_WEBHOOK_SECRET matches current dashboard endpoint. 2. Trigger manual invoice reconciliation job for affected customer_id."
    },
    {
        "id": "RB-104",
        "service_name": "core-ingest",
        "title": "API Ingestion 504 Gateway Timeouts on Large Batch Payloads",
        "symptoms": "504 Gateway Timeout on POST /v1/events, high memory usage on ingest workers, payloads exceeding 5MB failing.",
        "remediation": "1. Check load balancer idle timeout (must be >= 60s). 2. Advise enterprise client to chunk batch payloads under 2MB or switch to async S3 ingestion."
    },
    {
        "id": "RB-105",
        "service_name": "analytics-db",
        "title": "Dashboard Query Timeouts Due to Unindexed Full-Table Scans",
        "symptoms": "Analytics dashboards spinning or timing out, high read IOPS on ClickHouse/Postgres replica, slow export jobs.",
        "remediation": "1. Identify long-running queries (>30s) via pg_stat_activity and terminate runaway exports. 2. Verify daily partition pruning is active."
    },
    {
        "id": "RB-106",
        "service_name": "auth-service",
        "title": "SSO SAML Assertion Clock Skew Rejection",
        "symptoms": "Enterprise SSO logins failing with 'Invalid SAML assertion timestamp' or 403 Forbidden for Okta/Entra ID tenants.",
        "remediation": "1. Verify NTP time sync across auth-service nodes. 2. Increase SAML clock skew tolerance window to 180 seconds in tenant config."
    },
    {
        "id": "RB-107",
        "service_name": "webhook-worker",
        "title": "TLS Handshake Failures After Downstream Certificate Expiration",
        "symptoms": "Webhook deliveries failing with SSLCertVerificationError or TLS handshake timeout for specific enterprise endpoints.",
        "remediation": "1. Run openssl s_client check against customer webhook domain. 2. Notify customer contact of expired certificate; pause retries until renewed."
    },
    {
        "id": "RB-108",
        "service_name": "core-ingest",
        "title": "Rate Limiter Redis Exhaustion Causing False 429s",
        "symptoms": "Enterprise customers receiving 429 Too Many Requests well below their contracted API rate limit.",
        "remediation": "1. Inspect rate-limiter Redis memory usage. 2. Verify enterprise tier override flags are loaded in edge gateway cache."
    }
]

def main():
    # Combine title + symptoms into rich text for semantic embedding
    texts_to_embed = [f"{rb['title']}. Symptoms: {rb['symptoms']}" for rb in RUNBOOKS]
    result = vo.embed(texts_to_embed, model="voyage-4", input_type="document")

    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        register_vector(conn)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS runbooks (
                id VARCHAR(20) PRIMARY KEY,
                service_name VARCHAR(50) NOT NULL,
                title TEXT NOT NULL,
                symptoms TEXT NOT NULL,
                remediation TEXT NOT NULL,
                embedding vector(1024)
            );
        """)

        for rb, emb in zip(RUNBOOKS, result.embeddings):
            conn.execute(
                """
                INSERT INTO runbooks (id, service_name, title, symptoms, remediation, embedding)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    title = EXCLUDED.title,
                    symptoms = EXCLUDED.symptoms,
                    remediation = EXCLUDED.remediation,
                    embedding = EXCLUDED.embedding;
                """,
                (rb["id"], rb["service_name"], rb["title"], rb["symptoms"], rb["remediation"], emb)
            )
        conn.commit()
    print(f"Seeded {len(RUNBOOKS)} runbooks with Voyage-4 embeddings!")

if __name__ == "__main__":
    main()
