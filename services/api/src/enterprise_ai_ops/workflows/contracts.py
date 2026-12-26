from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from enterprise_ai_ops.connectors.contracts import JsonObject


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class WorkflowStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVAL_WAITING = "approval_waiting"
    APPROVED = "approved"
    EXECUTING = "executing"
    VERIFIED = "verified"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class ActionProposalCreate(StrictModel):
    investigation_id: UUID


class ApprovalBinding(StrictModel):
    proposal_id: UUID
    tenant_id: UUID
    requester_issuer: str
    requester_subject: str
    agent_id: UUID
    agent_definition_id: UUID
    connector_id: UUID
    target_id: UUID
    target_key: str
    target_auth_revision: int = 0
    environment: str
    operation: str
    parameters: JsonObject
    policy_version: str
    expires_at: datetime
    preconditions: list[JsonObject]
    postconditions: list[JsonObject]


class ApprovalDecision(StrictModel):
    approved: bool
    approval_hash: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    approval: ApprovalBinding | None = None
    reason: Annotated[str, Field(max_length=1000)] | None = None

    @model_validator(mode="after")
    def require_exact_approval_when_approved(self) -> "ApprovalDecision":
        if self.approved and (self.approval_hash is None or self.approval is None):
            raise ValueError("approved decisions require the exact approval data and hash")
        return self


class RemediationProposalRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    investigation_id: UUID
    agent_id: UUID
    agent_definition_id: UUID
    connector_id: UUID
    target_id: UUID
    target_key: str
    target_auth_revision: int = 0
    resource_id: UUID
    capability_id: UUID
    requester_issuer: str
    requester_subject: str
    operation: str
    parameters: JsonObject
    expected: JsonObject
    preconditions: list[JsonObject]
    postconditions: list[JsonObject]
    risk: str
    environment: str
    simulation: bool
    policy_version: str
    proposal_hash: str
    status: str
    created_at: datetime


class ApprovalRequestRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    proposal_id: UUID
    requester_issuer: str
    requester_subject: str
    status: ApprovalStatus
    approval: ApprovalBinding
    approval_hash: str
    expires_at: datetime
    decided_by_issuer: str | None
    decided_by_subject: str | None
    decision_reason: str | None
    decided_at: datetime | None
    created_at: datetime


class WorkflowVerification(StrictModel):
    verifier: str
    independent: bool
    passed: bool
    checked_postconditions: list[JsonObject]
    reason: str


class WorkflowRunRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    proposal_id: UUID
    approval_id: UUID
    idempotency_key: str
    status: WorkflowStatus
    state_history: list[str]
    before_metrics: JsonObject | None
    after_metrics: JsonObject | None
    execution_receipt: JsonObject | None
    verification: WorkflowVerification | None
    failure: JsonObject | None
    started_at: datetime
    completed_at: datetime | None


class ActionProposalResponse(StrictModel):
    proposal: RemediationProposalRecord
    approval: ApprovalRequestRecord
    workflow_run: WorkflowRunRecord


class ApprovalDecisionResponse(StrictModel):
    approval: ApprovalRequestRecord
    workflow_run: WorkflowRunRecord


class WorkflowExecuteRequest(StrictModel):
    idempotency_key: Annotated[str, Field(min_length=1, max_length=128)]
