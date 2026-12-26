import json
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.agents.contracts import AgentCapabilityRecord, AgentRecord
from enterprise_ai_ops.connectors.contracts import JsonObject


class AgentRepository(Protocol):
    async def list_current_capabilities(
        self,
        capability_ids: Sequence[UUID] | None = None,
    ) -> list[AgentCapabilityRecord]: ...

    async def create_definition(
        self,
        name: str,
        definition: JsonObject,
        definition_hash: str,
        capability_ids: Sequence[UUID],
        created_by: str,
    ) -> AgentRecord: ...

    async def list(self) -> list[AgentRecord]: ...

    async def get_active(self, agent_id: UUID) -> AgentRecord | None: ...


def _json(value: JsonObject) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class PostgresAgentRepository:
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        self._session = session
        self._tenant_id = tenant_id

    async def list_current_capabilities(
        self,
        capability_ids: Sequence[UUID] | None = None,
    ) -> list[AgentCapabilityRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT
                    capability.*,
                    manifest.version AS manifest_version,
                    connector.simulation AS connector_simulation,
                    target.id AS resolved_target_id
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
                  AND (
                    CAST(:capability_ids AS uuid[]) IS NULL
                    OR capability.id = ANY(CAST(:capability_ids AS uuid[]))
                  )
                  AND manifest.version = (
                    SELECT MAX(current.version)
                    FROM capability_manifest AS current
                    WHERE current.tenant_id = :tenant_id
                      AND current.connector_id = capability.connector_id
                  )
                ORDER BY capability.domain, capability.semantic_class, capability.id
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "capability_ids": list(capability_ids) if capability_ids is not None else None,
            },
        )
        return [AgentCapabilityRecord.model_validate(dict(row)) for row in result.mappings()]

    async def create_definition(
        self,
        name: str,
        definition: JsonObject,
        definition_hash: str,
        capability_ids: Sequence[UUID],
        created_by: str,
    ) -> AgentRecord:
        agent_result = await self._session.execute(
            text(
                """
                INSERT INTO agent (id, tenant_id, name, scope, active)
                VALUES (:id, :tenant_id, :name, CAST(:scope AS jsonb), true)
                ON CONFLICT (tenant_id, name) DO UPDATE SET
                    scope = EXCLUDED.scope,
                    active = true,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id, created_at
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": self._tenant_id,
                "name": name,
                "scope": _json(self._object_value(definition["scope"], "scope")),
            },
        )
        agent_row = agent_result.mappings().one()
        agent_id = UUID(str(agent_row["id"]))
        await self._session.execute(
            text(
                """
                UPDATE agent_definition
                SET active = false
                WHERE tenant_id = :tenant_id AND agent_id = :agent_id
                """
            ),
            {"tenant_id": self._tenant_id, "agent_id": agent_id},
        )
        version = await self._session.scalar(
            text(
                """
                SELECT COALESCE(MAX(version), 0) + 1
                FROM agent_definition
                WHERE tenant_id = :tenant_id AND agent_id = :agent_id
                """
            ),
            {"tenant_id": self._tenant_id, "agent_id": agent_id},
        )
        definition_id = uuid4()
        await self._session.execute(
            text(
                """
                INSERT INTO agent_definition (
                    id, tenant_id, agent_id, version, definition, definition_hash,
                    simulation, active
                )
                VALUES (
                    :id, :tenant_id, :agent_id, :version, CAST(:definition AS jsonb),
                    :definition_hash, :simulation, true
                )
                """
            ),
            {
                "id": definition_id,
                "tenant_id": self._tenant_id,
                "agent_id": agent_id,
                "version": int(version),
                "definition": _json(definition),
                "definition_hash": definition_hash,
                "simulation": bool(
                    self._object_value(definition.get("scope"), "scope").get("simulation") is True
                ),
            },
        )
        for capability_id in capability_ids:
            await self._session.execute(
                text(
                    """
                    INSERT INTO agent_capability (
                        id, tenant_id, definition_id, capability_id
                    )
                    VALUES (:id, :tenant_id, :definition_id, :capability_id)
                    """
                ),
                {
                    "id": uuid4(),
                    "tenant_id": self._tenant_id,
                    "definition_id": definition_id,
                    "capability_id": capability_id,
                },
            )
        return self._record(
            {
                "id": agent_id,
                "tenant_id": self._tenant_id,
                "name": name,
                "scope": definition["scope"],
                "active": True,
                "created_at": agent_row["created_at"],
                "updated_at": agent_row["created_at"],
                "definition_id": definition_id,
                "definition_version": int(version),
                "definition_hash": definition_hash,
                "definition": definition,
                "created_by": created_by,
            }
        )

    async def list(self) -> list[AgentRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT
                    agent.id, agent.tenant_id, agent.name, agent.scope, agent.active,
                    agent.created_at, agent.updated_at,
                    definition.id AS definition_id,
                    definition.version AS definition_version,
                    definition.definition_hash,
                    definition.definition,
                    COALESCE(
                        definition.definition ->> 'created_by',
                        'system:definition'
                    ) AS created_by
                FROM agent
                JOIN agent_definition AS definition
                  ON definition.agent_id = agent.id
                 AND definition.tenant_id = agent.tenant_id
                 AND definition.active = true
                WHERE agent.tenant_id = :tenant_id AND agent.active = true
                ORDER BY agent.name
                """
            ),
            {"tenant_id": self._tenant_id},
        )
        return [self._record(dict(row)) for row in result.mappings()]

    async def get_active(self, agent_id: UUID) -> AgentRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT
                    agent.id, agent.tenant_id, agent.name, agent.scope, agent.active,
                    agent.created_at, agent.updated_at,
                    definition.id AS definition_id,
                    definition.version AS definition_version,
                    definition.definition_hash,
                    definition.definition,
                    COALESCE(
                        definition.definition ->> 'created_by',
                        'system:definition'
                    ) AS created_by
                FROM agent
                JOIN agent_definition AS definition
                  ON definition.agent_id = agent.id
                 AND definition.tenant_id = agent.tenant_id
                 AND definition.active = true
                WHERE agent.tenant_id = :tenant_id
                  AND agent.id = :agent_id
                  AND agent.active = true
                """
            ),
            {"tenant_id": self._tenant_id, "agent_id": agent_id},
        )
        row = result.mappings().one_or_none()
        return self._record(dict(row)) if row is not None else None

    @staticmethod
    def _record(row: dict[str, object]) -> AgentRecord:
        scope = row["scope"]
        definition = row["definition"]
        if isinstance(scope, str):
            scope = json.loads(scope)
        if isinstance(definition, str):
            definition = json.loads(definition)
        return AgentRecord.model_validate(
            {
                **row,
                "scope": scope,
                "definition": definition,
            }
        )

    @staticmethod
    def _object_value(value: object, name: str) -> JsonObject:
        if not isinstance(value, dict):
            raise TypeError(f"agent {name} must be an object")
        return value
