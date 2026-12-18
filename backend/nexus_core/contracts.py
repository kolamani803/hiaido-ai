"""Typed contracts shared by planning, policy and connector workers."""
from enum import StrEnum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field

class RiskLevel(StrEnum):
    READ = "read"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    DESTRUCTIVE = "destructive"

class ActionStatus(StrEnum):
    PROPOSED = "proposed"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    DENIED = "denied"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    VERIFIED = "verified"

class ToolDescriptor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    integration_id: str = Field(min_length=1, max_length=128)
    tool_name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    risk: RiskLevel = RiskLevel.READ
    discovered_at: str | None = None
    source: str = "mcp"

class ActionProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: str
    actor_id: str
    integration_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    risk: RiskLevel
    rationale: str = Field(min_length=1, max_length=4000)
    evidence_refs: list[str] = Field(default_factory=list, max_length=100)
    idempotency_key: str = Field(min_length=8, max_length=200)

class PolicyDecision(BaseModel):
    allowed: bool
    requires_approval: bool = False
    reason: str
    risk: RiskLevel
