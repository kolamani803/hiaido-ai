import json
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.connectors.contracts import JsonObject
from enterprise_ai_ops.dashboards.contracts import (
    DashboardCapabilityRecord,
    DashboardRecord,
)


class DashboardRepository(Protocol):
    async def list_current_capabilities(
        self,
        capability_ids: Sequence[UUID],
    ) -> list[DashboardCapabilityRecord]: ...

    async def create_version(
        self,
        name: str,
        schema: JsonObject,
        provenance: JsonObject,
        generated_by: str,
        simulation: bool,
    ) -> DashboardRecord: ...

    async def list(self) -> list[DashboardRecord]: ...


def _json(value: JsonObject) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class PostgresDashboardRepository:
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        self._session = session
        self._tenant_id = tenant_id

    async def list_current_capabilities(
        self,
        capability_ids: Sequence[UUID],
    ) -> list[DashboardCapabilityRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT
                    capability.*,
                    manifest.version AS manifest_version,
                    connector.simulation AS connector_simulation,
                    target.id AS resolved_target_id,
                    target.auth_revision AS resolved_target_auth_revision
                FROM capability
                JOIN connector
                  ON connector.id = capability.connector_id
                 AND connector.tenant_id = capability.tenant_id
                JOIN capability_manifest AS manifest
                  ON manifest.id = capability.manifest_id
                 AND manifest.tenant_id = capability.tenant_id
                LEFT JOIN execution_target AS target
                  ON target.tenant_id = capability.tenant_id
                 AND target.connector_id = capability.connector_id
                 AND target.target_key = capability.target_selector_metadata ->> 'target_key'
                 AND target.onboarding_status = 'ready'
                 AND target.auth_revision > 0
                WHERE capability.tenant_id = :tenant_id
                  AND capability.id = ANY(CAST(:capability_ids AS uuid[]))
                  AND manifest.version = (
                    SELECT MAX(current.version)
                    FROM capability_manifest AS current
                    WHERE current.tenant_id = :tenant_id
                      AND current.connector_id = capability.connector_id
                  )
                ORDER BY capability.domain, capability.semantic_class, capability.id
                """
            ),
            {"tenant_id": self._tenant_id, "capability_ids": list(capability_ids)},
        )
        return [DashboardCapabilityRecord.model_validate(dict(row)) for row in result.mappings()]

    async def create_version(
        self,
        name: str,
        schema: JsonObject,
        provenance: JsonObject,
        generated_by: str,
        simulation: bool,
    ) -> DashboardRecord:
        dashboard_result = await self._session.execute(
            text(
                """
                INSERT INTO dashboard (id, tenant_id, name, simulation)
                VALUES (:id, :tenant_id, :name, :simulation)
                ON CONFLICT (tenant_id, name) DO UPDATE SET
                    simulation = EXCLUDED.simulation,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id, simulation, created_at, updated_at
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": self._tenant_id,
                "name": name,
                "simulation": simulation,
            },
        )
        dashboard = dashboard_result.mappings().one()
        dashboard_id = UUID(str(dashboard["id"]))
        version = int(
            await self._session.scalar(
                text(
                    """
                    SELECT COALESCE(MAX(version), 0) + 1
                    FROM dashboard_version
                    WHERE tenant_id = :tenant_id AND dashboard_id = :dashboard_id
                    """
                ),
                {"tenant_id": self._tenant_id, "dashboard_id": dashboard_id},
            )
        )
        version_id = uuid4()
        await self._session.execute(
            text(
                """
                INSERT INTO dashboard_version (
                    id, tenant_id, dashboard_id, version, schema, provenance
                )
                VALUES (
                    :id, :tenant_id, :dashboard_id, :version,
                    CAST(:schema AS jsonb), CAST(:provenance AS jsonb)
                )
                """
            ),
            {
                "id": version_id,
                "tenant_id": self._tenant_id,
                "dashboard_id": dashboard_id,
                "version": version,
                "schema": _json(schema),
                "provenance": _json(provenance),
            },
        )
        return self._record(
            {
                "id": dashboard_id,
                "tenant_id": self._tenant_id,
                "name": name,
                "simulation": dashboard["simulation"],
                "created_at": dashboard["created_at"],
                "updated_at": dashboard["updated_at"],
                "version_id": version_id,
                "version": version,
                "schema": schema,
                "provenance": provenance,
                "generated_by": generated_by,
            }
        )

    async def list(self) -> list[DashboardRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT
                    dashboard.id, dashboard.tenant_id, dashboard.name,
                    dashboard.simulation, dashboard.created_at, dashboard.updated_at,
                    version.id AS version_id, version.version, version.schema,
                    version.provenance,
                    version.provenance ->> 'generated_by' AS generated_by
                FROM dashboard
                JOIN dashboard_version AS version
                  ON version.dashboard_id = dashboard.id
                 AND version.tenant_id = dashboard.tenant_id
                 AND version.version = (
                    SELECT MAX(current.version)
                    FROM dashboard_version AS current
                    WHERE current.tenant_id = dashboard.tenant_id
                      AND current.dashboard_id = dashboard.id
                 )
                WHERE dashboard.tenant_id = :tenant_id
                ORDER BY dashboard.name
                """
            ),
            {"tenant_id": self._tenant_id},
        )
        return [self._record(dict(row)) for row in result.mappings()]

    @staticmethod
    def _record(row: dict[str, object]) -> DashboardRecord:
        schema = row["schema"]
        provenance = row["provenance"]
        if isinstance(schema, str):
            schema = json.loads(schema)
        if isinstance(provenance, str):
            provenance = json.loads(provenance)
        return DashboardRecord.model_validate(
            {
                **row,
                "schema": schema,
                "provenance": provenance,
            }
        )
