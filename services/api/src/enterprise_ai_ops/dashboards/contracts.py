from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from enterprise_ai_ops.connectors.contracts import CapabilityRecord, JsonObject, Operation


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class DashboardPanelType(StrEnum):
    KPI = "kpi"
    TABLE = "table"
    TIMELINE = "timeline"


class DashboardPanelOptions(StrictModel):
    visualization: Literal["scalar", "line", "rows"]


class DashboardPanelRequest(StrictModel):
    type: DashboardPanelType
    capability_id: UUID
    source_field: Annotated[str, Field(min_length=1, max_length=500)]
    title: Annotated[str, Field(min_length=1, max_length=300)] | None = None


class DashboardGenerateRequest(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    capability_ids: Annotated[list[UUID], Field(min_length=1, max_length=100)]
    panels: list[DashboardPanelRequest] = Field(default_factory=list, max_length=100)

    @field_validator("capability_ids")
    @classmethod
    def unique_capability_ids(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("capability references must be unique")
        return value

    @field_validator("panels")
    @classmethod
    def unique_panels(
        cls,
        value: list[DashboardPanelRequest],
    ) -> list[DashboardPanelRequest]:
        keys = [(panel.capability_id, panel.type, panel.source_field) for panel in value]
        if len(keys) != len(set(keys)):
            raise ValueError("panel references must be unique")
        return value


class DashboardDataBinding(StrictModel):
    tenant_id: UUID
    capability_id: UUID
    connector_id: UUID
    manifest_id: UUID
    manifest_version: int
    operation: Operation
    source_field: str
    target_selector: JsonObject
    target_id: UUID | None = None
    target_auth_revision: int | None = None


class DashboardPanel(StrictModel):
    id: str
    type: DashboardPanelType
    title: str
    binding: DashboardDataBinding
    options: DashboardPanelOptions


class DashboardDefinition(StrictModel):
    schema_version: Literal["1"]
    tenant_id: UUID
    name: str
    simulation: bool
    panels: list[DashboardPanel]
    provenance: JsonObject


class DashboardCapabilityRecord(CapabilityRecord):
    connector_simulation: bool
    resolved_target_id: UUID | None = None
    resolved_target_auth_revision: int | None = None


class DashboardRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    name: str
    simulation: bool
    created_at: datetime
    updated_at: datetime
    version_id: UUID
    version: int
    definition: DashboardDefinition = Field(alias="schema")
    provenance: JsonObject
    generated_by: str
