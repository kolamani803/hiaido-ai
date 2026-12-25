from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from enterprise_ai_ops.connectors.contracts import JsonObject


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ResourceClass(StrEnum):
    COMPUTE_TARGET = "compute.target"
    WORKLOAD = "workload"
    BUSINESS_SERVICE = "business_service"
    STORAGE = "storage"
    DEPENDENCY = "dependency"


class RelationshipType(StrEnum):
    DEPENDS_ON = "depends_on"
    RUNS_ON = "runs_on"
    MOUNTS = "mounts"
    MONITORS = "monitors"
    AFFECTS = "affects"


class RelationStatus(StrEnum):
    CONFIRMED = "confirmed"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


class NormalizedGraphResource(StrictModel):
    resource_key: Annotated[str, Field(min_length=1, max_length=1000)]
    target_key: Annotated[str, Field(min_length=1, max_length=200)]
    display_name: Annotated[str, Field(min_length=1, max_length=500)]
    resource_class: ResourceClass
    attributes: JsonObject = Field(default_factory=dict)
    provenance: JsonObject
    source_record: JsonObject
    evidence_reference: Annotated[str, Field(min_length=1, max_length=2000)]
    observed_at: datetime
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]


class NormalizedGraphRelationship(StrictModel):
    source_resource_key: Annotated[str, Field(min_length=1, max_length=1000)]
    destination_resource_key: Annotated[str, Field(min_length=1, max_length=1000)]
    target_key: Annotated[str, Field(min_length=1, max_length=200)]
    relation_type: RelationshipType
    relation_status: RelationStatus
    provenance: JsonObject
    source_record: JsonObject
    evidence_reference: Annotated[str, Field(min_length=1, max_length=2000)]
    observed_at: datetime
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]


class NormalizedGraphDiscovery(StrictModel):
    resources: list[NormalizedGraphResource]
    relationships: list[NormalizedGraphRelationship]


class GraphIngestRequest(StrictModel):
    connector_id: UUID


class GraphIngestResult(StrictModel):
    connector_id: UUID
    resources_ingested: int
    relationships_ingested: int
    evidence_ingested: int


class GraphEvidence(StrictModel):
    id: UUID
    tenant_id: UUID
    connector_id: UUID
    target_id: UUID
    subject_type: str
    resource_id: UUID | None
    relationship_id: UUID | None
    source_reference: str
    provenance: JsonObject
    source_record: JsonObject
    observed_at: datetime
    ingested_at: datetime
    confidence: float


class GraphResourceRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    connector_id: UUID
    target_id: UUID
    resource_key: str
    display_name: str
    resource_class: ResourceClass
    attributes: JsonObject
    provenance: JsonObject
    source_record: JsonObject
    observed_at: datetime
    ingested_at: datetime
    confidence: float
    evidence: list[GraphEvidence] = Field(default_factory=list)


class GraphRelationshipRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    connector_id: UUID
    target_id: UUID
    source_resource_id: UUID
    destination_resource_id: UUID
    relation_type: RelationshipType
    relation_status: RelationStatus
    provenance: JsonObject
    source_record: JsonObject
    observed_at: datetime
    ingested_at: datetime
    confidence: float
    evidence: list[GraphEvidence] = Field(default_factory=list)


class GraphNeighbor(StrictModel):
    resource: GraphResourceRecord
    relationship: GraphRelationshipRecord
    direction: str
    depth: int


class GraphNeighborResponse(StrictModel):
    resource_id: UUID
    depth: int
    neighbors: list[GraphNeighbor]
