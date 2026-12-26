import hashlib
from typing import Literal
from uuid import UUID

from enterprise_ai_ops.connectors.contracts import (
    JsonObject,
    JsonValue,
    Operation,
    VerificationStatus,
)
from enterprise_ai_ops.dashboards.contracts import (
    DashboardCapabilityRecord,
    DashboardDataBinding,
    DashboardDefinition,
    DashboardGenerateRequest,
    DashboardPanel,
    DashboardPanelOptions,
    DashboardPanelRequest,
    DashboardPanelType,
    DashboardRecord,
)
from enterprise_ai_ops.dashboards.repository import DashboardRepository


class DashboardPolicyError(ValueError):
    pass


class DashboardService:
    def __init__(self, repository: DashboardRepository) -> None:
        self._repository = repository

    async def generate(
        self,
        request: DashboardGenerateRequest,
        *,
        tenant_id: str,
        generated_by: str,
    ) -> DashboardRecord:
        capabilities = await self._repository.list_current_capabilities(request.capability_ids)
        requested = set(request.capability_ids)
        returned = {capability.id for capability in capabilities}
        if requested != returned:
            raise DashboardPolicyError(
                "capability is not current or does not belong to this tenant"
            )
        for capability in capabilities:
            if capability.operation is not Operation.READ:
                raise DashboardPolicyError("write capabilities cannot bind dashboard panels")
            if not capability.enabled:
                raise DashboardPolicyError("dashboard capabilities must be enabled")
            if capability.verification_status is not VerificationStatus.APPROVED:
                raise DashboardPolicyError("dashboard capabilities must be approved")
            if capability.output_schema is None:
                raise DashboardPolicyError("dashboard capabilities require an output schema")

        capability_map = {capability.id: capability for capability in capabilities}
        requested_panels = request.panels or self._auto_panel_requests(capabilities)
        panels = [
            self._panel(panel, capability_map, UUID(tenant_id), request.name)
            for panel in requested_panels
        ]
        if not panels:
            raise DashboardPolicyError("no declarative panels can be derived from schemas")
        simulation = all(capability.connector_simulation for capability in capabilities)
        provenance_capabilities: list[JsonValue] = [str(value) for value in sorted(requested)]
        provenance: dict[str, JsonValue] = {
            "generated_by": generated_by,
            "generator": "capability_schema_planner",
            "simulation": simulation,
            "tenant_injected": True,
            "arbitrary_code_allowed": False,
            "capability_ids": provenance_capabilities,
        }
        definition = DashboardDefinition(
            schema_version="1",
            tenant_id=UUID(tenant_id),
            name=request.name,
            simulation=simulation,
            panels=panels,
            provenance=provenance,
        )
        schema = definition.model_dump(mode="json")
        return await self._repository.create_version(
            request.name,
            schema,
            provenance,
            generated_by,
            simulation,
        )

    async def list_dashboards(self) -> list[DashboardRecord]:
        return await self._repository.list()

    def _panel(
        self,
        panel: DashboardPanelRequest,
        capabilities: dict[UUID, DashboardCapabilityRecord],
        tenant_id: UUID,
        dashboard_name: str,
    ) -> DashboardPanel:
        capability = capabilities.get(panel.capability_id)
        if capability is None:
            raise DashboardPolicyError("panel capability is outside the requested allowlist")
        schema_fields = self._schema_fields(capability.output_schema or {})
        field_schema = schema_fields.get(panel.source_field)
        if field_schema is None:
            raise DashboardPolicyError(
                f"binding field {panel.source_field!r} is absent from the capability schema"
            )
        if (
            capability.resolved_target_id is None
            or capability.resolved_target_auth_revision is None
            or capability.resolved_target_auth_revision <= 0
        ):
            raise DashboardPolicyError(
                "capability target selector does not resolve to one current execution target"
            )
        visualization: Literal["scalar", "line", "rows"]
        if panel.type is DashboardPanelType.TABLE:
            if not _is_collection(field_schema):
                raise DashboardPolicyError("table panels must bind to an array or object field")
            visualization = "rows"
        elif not _is_numeric(field_schema):
            raise DashboardPolicyError("KPI and timeline panels require a numeric schema field")
        elif panel.type is DashboardPanelType.TIMELINE:
            visualization = "line"
        else:
            visualization = "scalar"
        stable = "|".join(
            (
                str(tenant_id),
                dashboard_name,
                str(capability.id),
                panel.type.value,
                panel.source_field,
            )
        )
        panel_id = "panel-" + hashlib.sha256(stable.encode("utf-8")).hexdigest()[:24]
        title = panel.title or self._title(panel.type, panel.source_field, capability.domain)
        return DashboardPanel(
            id=panel_id,
            type=panel.type,
            title=title,
            binding=DashboardDataBinding(
                tenant_id=tenant_id,
                capability_id=capability.id,
                connector_id=capability.connector_id,
                manifest_id=capability.manifest_id,
                manifest_version=capability.manifest_version,
                operation=capability.operation,
                source_field=panel.source_field,
                target_selector=capability.target_selector_metadata,
                target_id=capability.resolved_target_id,
                target_auth_revision=capability.resolved_target_auth_revision,
            ),
            options=DashboardPanelOptions(visualization=visualization),
        )

    def _auto_panel_requests(
        self,
        capabilities: list[DashboardCapabilityRecord],
    ) -> list[DashboardPanelRequest]:
        panels: list[DashboardPanelRequest] = []
        for capability in capabilities:
            fields = self._schema_fields(capability.output_schema or {})
            utilization = [
                path
                for path, schema in fields.items()
                if "utilization" in path.lower() and _is_numeric(schema)
            ]
            if utilization:
                field = utilization[0]
                panels.append(
                    DashboardPanelRequest(
                        type=DashboardPanelType.KPI,
                        capability_id=capability.id,
                        source_field=field,
                    )
                )
                panels.append(
                    DashboardPanelRequest(
                        type=DashboardPanelType.TIMELINE,
                        capability_id=capability.id,
                        source_field=field,
                    )
                )
                continue
            collection = next(
                (path for path, schema in fields.items() if _is_collection(schema)),
                None,
            )
            if collection is not None:
                panels.append(
                    DashboardPanelRequest(
                        type=DashboardPanelType.TABLE,
                        capability_id=capability.id,
                        source_field=collection,
                    )
                )
        return panels

    @classmethod
    def _schema_fields(cls, schema: JsonObject) -> dict[str, JsonObject]:
        fields: dict[str, JsonObject] = {}
        properties = schema.get("properties")
        if isinstance(properties, dict):
            for field, value in properties.items():
                if not isinstance(value, dict):
                    continue
                fields[field] = value
                value_type = value.get("type")
                if value_type == "array" and isinstance(value.get("items"), dict):
                    items = value["items"]
                    item_properties = items.get("properties") if isinstance(items, dict) else None
                    if isinstance(item_properties, dict):
                        for nested_field, nested_value in item_properties.items():
                            if isinstance(nested_value, dict):
                                fields[f"{field}.{nested_field}"] = nested_value
        return fields

    @staticmethod
    def _title(panel_type: DashboardPanelType, source_field: str, domain: str) -> str:
        label = source_field.rsplit(".", 1)[-1].replace("_", " ").title()
        return f"{domain.title()} {label} {panel_type.value.title()}"


def _is_numeric(schema: JsonObject) -> bool:
    value_type = schema.get("type")
    return value_type in {"number", "integer"} or (
        isinstance(value_type, list) and any(value in {"number", "integer"} for value in value_type)
    )


def _is_collection(schema: JsonObject) -> bool:
    return schema.get("type") in {"array", "object"}
