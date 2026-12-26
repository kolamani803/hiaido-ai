from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from enterprise_ai_ops.connectors.contracts import JsonObject


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class InvestigationStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class InvestigationTaskStatus(StrEnum):
    COMPLETED = "completed"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class FindingKind(StrEnum):
    OBSERVATION = "observation"
    HYPOTHESIS = "hypothesis"
    RECOMMENDATION = "recommendation"


class EvidenceStatus(StrEnum):
    CHECKED = "checked"
    UNAVAILABLE = "unavailable"
    CONFLICT = "conflict"


class InvestigationCreate(StrictModel):
    connector_id: UUID
    target_id: UUID | None = None
    resource_id: UUID | None = None
    query: Annotated[str, Field(min_length=1, max_length=500)] | None = None

    @model_validator(mode="after")
    def require_resource_selector(self) -> "InvestigationCreate":
        if (self.resource_id is None) == (self.query is None):
            raise ValueError("exactly one of resource_id or query is required")
        return self


class EvidenceReference(StrictModel):
    id: str
    source: str
    reference: str
    status: EvidenceStatus
    simulation: bool
    task_id: UUID | None = None
    data: JsonObject = Field(default_factory=dict)


class InvestigationPlanTask(StrictModel):
    task_type: str
    domain: str
    capability_id: UUID | None = None
    description: str


class InvestigationPlan(StrictModel):
    strategy: str
    scenario_key: str
    selected_agent_id: UUID
    selected_definition_id: UUID
    tasks: list[InvestigationPlanTask]
    model_call: bool = False
    simulation: bool = True


class InvestigationFinding(StrictModel):
    kind: FindingKind
    statement: str
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]
    evidence_refs: list[str]


class InvestigationChecks(StrictModel):
    checked: list[str]
    unavailable: list[str]
    conflicts: list[str]


class InvestigationTaskRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    investigation_id: UUID
    task_type: str
    domain: str
    capability_id: UUID | None
    status: InvestigationTaskStatus
    evidence_refs: list[str]
    evidence: JsonObject
    error: str | None
    created_at: datetime
    completed_at: datetime | None


class InvestigationRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    connector_id: UUID
    resource_id: UUID
    agent_id: UUID
    agent_definition_id: UUID
    requester_issuer: str
    requester_subject: str
    query: str | None
    scenario_key: str
    status: InvestigationStatus
    plan: InvestigationPlan
    evidence_refs: list[EvidenceReference]
    findings: list[InvestigationFinding]
    confidence: float
    confidence_reason: str | None
    checks: InvestigationChecks
    created_at: datetime
    completed_at: datetime | None
    tasks: list[InvestigationTaskRecord] = Field(default_factory=list)


class ScenarioDefinition(StrictModel):
    key: str
    description: str
    aliases: list[str]
    resource_keys: list[str]
    metric_semantic_class: str
    metric_field: str
    threshold: float
    comparison: str
    minimum_tasks: int = 3
    action_operation: str
    action_semantic_class: str
    action_parameters: JsonObject
    action_risk: str
    preconditions: list[JsonObject]
    postconditions: list[JsonObject]
    before_metrics: JsonObject
    expected_after_metrics: JsonObject
    expected: JsonObject = Field(default_factory=dict)

    def matches_query(self, query: str) -> bool:
        normalized = " ".join(query.lower().split())
        return normalized in self.aliases or any(alias in normalized for alias in self.aliases)

    def matches_resource(self, resource_key: str) -> bool:
        return resource_key in self.resource_keys


class ScenarioSamples(StrictModel):
    values: dict[str, JsonObject]

    def for_semantic_class(self, semantic_class: str) -> JsonObject | None:
        value = self.values.get(semantic_class)
        return value


JsonLike = dict[str, Any]
