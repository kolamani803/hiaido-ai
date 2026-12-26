from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

type JsonScalar = str | int | float | bool | None
type JsonValue = JsonScalar | list[JsonValue] | dict[str, JsonValue]
type JsonObject = dict[str, JsonValue]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ConnectorTransport(StrEnum):
    IN_PROCESS = "in_process"


class ConnectorStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    ERROR = "error"


class DiscoveryStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Operation(StrEnum):
    READ = "read"
    WRITE = "write"


class Risk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class VerificationStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class TargetOnboardingStatus(StrEnum):
    DISCOVERED = "discovered"
    READY = "ready"
    DISABLED = "disabled"


class ConnectorCreate(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    environment: Annotated[str, Field(min_length=1, max_length=100)]
    simulation: bool = True
    transport: ConnectorTransport
    adapter_key: Annotated[str, Field(min_length=1, max_length=100)]
    credential_ref: (
        Annotated[
            str,
            Field(
                min_length=1,
                max_length=500,
                pattern=r"^(vault|kms|secret-manager)://[A-Za-z0-9._:/=@+-]+$",
            ),
        ]
        | None
    ) = None

    @model_validator(mode="after")
    def require_safe_simulation_transport(self) -> "ConnectorCreate":
        if self.simulation and self.transport is not ConnectorTransport.IN_PROCESS:
            raise ValueError("simulation connectors must use the in-process transport")
        return self


class ConnectorRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    name: str
    environment: str
    simulation: bool
    transport: ConnectorTransport
    adapter_key: str
    status: ConnectorStatus
    credential_ref: str | None = Field(default=None, exclude=True)
    created_at: datetime
    updated_at: datetime


class MCPAnnotations(StrictModel):
    title: str | None = None
    read_only_hint: bool | None = Field(default=None, alias="readOnlyHint")
    destructive_hint: bool | None = Field(default=None, alias="destructiveHint")
    idempotent_hint: bool | None = Field(default=None, alias="idempotentHint")
    open_world_hint: bool | None = Field(default=None, alias="openWorldHint")


class MCPTool(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=500)]
    description: str | None = None
    input_schema: JsonObject = Field(alias="inputSchema")
    output_schema: JsonObject | None = Field(default=None, alias="outputSchema")
    annotations: MCPAnnotations = Field(default_factory=MCPAnnotations)
    metadata: JsonObject = Field(default_factory=dict, alias="_meta")


class MCPResource(StrictModel):
    uri: Annotated[str, Field(min_length=1, max_length=2000)]
    name: Annotated[str, Field(min_length=1, max_length=500)]
    description: str | None = None
    mime_type: str | None = Field(default=None, alias="mimeType")
    metadata: JsonObject = Field(default_factory=dict, alias="_meta")


class AdapterServer(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=500)]
    version: Annotated[str, Field(min_length=1, max_length=100)]
    protocol_version: Annotated[str, Field(min_length=1, max_length=100)] = Field(
        alias="protocolVersion"
    )


class AdapterTarget(StrictModel):
    key: Annotated[str, Field(min_length=1, max_length=200)]
    display_name: Annotated[str, Field(min_length=1, max_length=300)]
    selector_metadata: JsonObject
    metadata: JsonObject = Field(default_factory=dict)


class AdapterDiscovery(StrictModel):
    server: AdapterServer
    tools: list[MCPTool]
    resources: list[MCPResource] = Field(default_factory=list)
    targets: list[AdapterTarget] = Field(default_factory=list)


class ExecutionTargetRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    connector_id: UUID
    target_key: str
    display_name: str
    selector_metadata: JsonObject
    metadata: JsonObject
    onboarding_status: TargetOnboardingStatus
    auth_revision: int
    credential_ref: str | None = Field(default=None, exclude=True)
    onboarded_at: datetime | None
    onboarded_by: str | None
    discovered_at: datetime


class DiscoveryRunRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    connector_id: UUID
    manifest_id: UUID | None
    status: DiscoveryStatus
    fingerprint: str | None
    manifest_version: int | None
    error: str | None
    started_at: datetime
    completed_at: datetime | None


class CapabilityManifestRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    connector_id: UUID
    version: int
    fingerprint: str
    source_document: JsonObject
    created_at: datetime


class NormalizedCapability(StrictModel):
    original_server: str
    original_tool: str
    semantic_class: str
    domain: str
    operation: Operation
    risk: Risk
    input_schema: JsonObject
    output_schema: JsonObject | None
    target_selector_metadata: JsonObject
    source_metadata: JsonObject
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]


class CapabilityRecord(NormalizedCapability):
    id: UUID
    tenant_id: UUID
    connector_id: UUID
    manifest_id: UUID
    verification_status: VerificationStatus
    enabled: bool
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None
    reviewed_by: str | None
    manifest_version: int


class ReviewRequest(StrictModel):
    approved: bool
    semantic_class: (
        Annotated[str, Field(min_length=1, max_length=200, pattern=r"^[a-z][a-z0-9_.-]*$")] | None
    ) = None
    domain: (
        Annotated[str, Field(min_length=1, max_length=200, pattern=r"^[a-z][a-z0-9_.-]*$")] | None
    ) = None
    reason: Annotated[str, Field(max_length=1000)] | None = None


class TargetOnboardingRequest(StrictModel):
    approved: bool
    credential_ref: (
        Annotated[
            str,
            Field(
                min_length=1,
                max_length=500,
                pattern=r"^(vault|kms|secret-manager)://[A-Za-z0-9._:/=@+-]+$",
            ),
        ]
        | None
    ) = None
    reason: Annotated[str, Field(max_length=1000)] | None = None

    @model_validator(mode="after")
    def require_reference_when_approved(self) -> "TargetOnboardingRequest":
        if self.approved and self.credential_ref is None:
            raise ValueError("approved targets require a credential reference")
        return self
