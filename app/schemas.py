"""Pydantic models for strict JSON output and API payloads."""
from pydantic import BaseModel, Field, field_validator
from typing import Literal, List, Optional

class TriageDecision(BaseModel):
    severity: Literal["SEV1", "SEV2", "SEV3"]
    assigned_team: Literal["platform-infra", "auth-security", "billing", "core-api"]
    affected_services: List[str]
    root_cause_hypothesis: str = Field(description="Concise technical explanation based on tool outputs")
    draft_customer_response: str = Field(description="Empathetic, clear status update for the customer")
    requires_immediate_page: bool
    matched_runbook_ids: List[str] = Field(
        default_factory=list,
        description="IDs of relevant runbooks retrieved via search_runbooks (e.g. ['RB-101']), or empty if none apply"
    )

class TriageRequest(BaseModel):
    raw_input: str = Field(min_length=5, description="Raw bug report, alert, or customer ticket")
    customer_id: Optional[str] = Field(default=None, description="Optional customer ID, e.g., cust_acme")

    @field_validator("customer_id")
    @classmethod
    def blank_means_unknown(cls, value: str | None) -> str | None:
        return value or None

class TriageTicketResponse(BaseModel):
    id: int
    customer_id: Optional[str]
    status: str
    decision: TriageDecision