from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from enterprise_ai_ops.connectors.contracts import CapabilityRecord, JsonObject, Operation


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class AgentBuildRequest(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    capability_ids: (
        Annotated[
            list[UUID],
            Field(min_length=1, max_length=200),
        ]
        | None
    ) = None
    description: Annotated[str, Field(max_length=2000)] | None = None

    @field_validator("capability_ids")
    @classmethod
    def unique_capability_ids(cls, value: list[UUID] | None) -> list[UUID] | None:
        if value is not None and len(value) != len(set(value)):
            raise ValueError("capability references must be unique")
        return value


class AgentScope(StrictModel):
    tenant_id: UUID
    domains: list[str]
    connector_ids: list[UUID]
    target_keys: list[str]
    target_ids: list[UUID] = Field(default_factory=list)
    simulation: bool


class AgentCapability(StrictModel):
    id: UUID
    connector_id: UUID
    manifest_id: UUID
    manifest_version: int
    domain: str
    semantic_class: str
    operation: Operation
    output_schema: JsonObject | None
    target_selector: JsonObject
    target_id: UUID | None = None
    target_auth_revision: int | None = None

    def binding_key(self) -> tuple[object, ...]:
        return (
            self.id,
            self.connector_id,
            self.manifest_id,
            self.manifest_version,
            self.domain,
            self.semantic_class,
            self.operation,
            self.output_schema,
            self.target_selector,
            self.target_id,
            self.target_auth_revision,
        )


class AgentCapabilityRecord(CapabilityRecord):
    connector_simulation: bool
    resolved_target_id: UUID | None = None
    resolved_target_auth_revision: int | None = None


class AgentDefinition(StrictModel):
    name: str
    description: str | None
    read_only: bool = True
    capability_ids: list[UUID]
    capabilities_by_domain: dict[str, list[AgentCapability]]
    scope: AgentScope
    created_by: str


class AgentRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    name: str
    scope: AgentScope
    active: bool
    created_at: datetime
    updated_at: datetime
    definition_id: UUID
    definition_version: int
    definition_hash: str
    definition: AgentDefinition
    created_by: str


class AgentExecuteRequest(StrictModel):
    capability_id: UUID | None = None
    target_id: UUID | None = None
    input: JsonObject = Field(default_factory=dict)


class AgentExecutionEvidence(StrictModel):
    capability_id: UUID
    connector_id: UUID
    manifest_id: UUID
    manifest_version: int
    domain: str
    semantic_class: str
    operation: Operation
    data: JsonObject
    provenance: JsonObject


class AgentExecutionResult(StrictModel):
    agent_id: UUID
    definition_id: UUID
    evidence: AgentExecutionEvidence


class AgentCardPublishRequest(StrictModel):
    expires_in_seconds: Annotated[int, Field(ge=60, le=3600)] = 900


class AgentCardRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    agent_id: UUID
    definition_id: UUID
    definition_version: int
    card: JsonObject
    card_hash: str
    status: str
    published_by: str
    published_at: datetime
    expires_at: datetime


class AgentEvaluationRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    agent_id: UUID
    definition_id: UUID
    card_id: UUID
    passed: bool
    checks: JsonObject
    threshold: float
    evaluated_by: str
    evaluated_at: datetime


class AgentDelegationRequest(StrictModel):
    card_id: UUID
    capability_id: UUID
    target_id: UUID
    input: JsonObject = Field(default_factory=dict)
    idempotency_key: Annotated[str, Field(min_length=1, max_length=128)]
    expires_in_seconds: Annotated[int, Field(ge=30, le=900)] = 300


class AgentDelegationRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    card_id: UUID
    agent_id: UUID
    definition_id: UUID
    requester_issuer: str
    requester_subject: str
    capability_id: UUID
    target_id: UUID
    idempotency_key: str
    status: str
    request: JsonObject
    result: JsonObject | None
    failure: JsonObject | None
    created_at: datetime
    expires_at: datetime
    completed_at: datetime | None


class AgentSuspendRequest(StrictModel):
    reason: Annotated[str, Field(min_length=1, max_length=1000)]
