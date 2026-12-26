import json
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.agents.contracts import (
    AgentCapabilityRecord,
    AgentCardRecord,
    AgentDelegationRecord,
    AgentEvaluationRecord,
    AgentRecord,
)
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

    async def create_card(
        self,
        card: AgentCardRecord,
    ) -> AgentCardRecord: ...

    async def get_card(self, card_id: UUID) -> AgentCardRecord | None: ...

    async def list_cards(self) -> Sequence[AgentCardRecord]: ...

    async def set_card_status(self, card_id: UUID, status: str) -> AgentCardRecord: ...

    async def create_evaluation(
        self,
        evaluation: AgentEvaluationRecord,
    ) -> AgentEvaluationRecord: ...

    async def passing_evaluation_for_card(
        self,
        card_id: UUID,
    ) -> AgentEvaluationRecord | None: ...

    async def existing_delegation(
        self,
        idempotency_key: str,
    ) -> AgentDelegationRecord | None: ...

    async def create_delegation(
        self,
        delegation: AgentDelegationRecord,
    ) -> AgentDelegationRecord: ...

    async def suspend_agent(
        self,
        agent_id: UUID,
        *,
        actor_issuer: str,
        actor_subject: str,
        reason: str,
    ) -> AgentRecord: ...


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
                WHERE agent.active = true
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
        agent_row_result = agent_result.mappings().one_or_none()
        if agent_row_result is None:
            raise PermissionError("suspended agents cannot be rebuilt")
        agent_row = agent_row_result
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

    async def create_card(self, card: AgentCardRecord) -> AgentCardRecord:
        await self._session.execute(
            text(
                """
                UPDATE a2a_card
                SET status = 'superseded'
                WHERE tenant_id = :tenant_id
                  AND agent_id = :agent_id
                  AND status IN ('draft', 'active')
                """
            ),
            {"tenant_id": self._tenant_id, "agent_id": card.agent_id},
        )
        result = await self._session.execute(
            text(
                """
                INSERT INTO a2a_card (
                    id, tenant_id, agent_id, definition_id, definition_version,
                    card, card_hash, status, published_by, published_at, expires_at
                )
                VALUES (
                    :id, :tenant_id, :agent_id, :definition_id, :definition_version,
                    CAST(:card AS jsonb), :card_hash, :status, :published_by,
                    :published_at, :expires_at
                )
                RETURNING *
                """
            ),
            {
                "id": card.id,
                "tenant_id": card.tenant_id,
                "agent_id": card.agent_id,
                "definition_id": card.definition_id,
                "definition_version": card.definition_version,
                "card": _json(card.card),
                "card_hash": card.card_hash,
                "status": card.status,
                "published_by": card.published_by,
                "published_at": card.published_at,
                "expires_at": card.expires_at,
            },
        )
        return AgentCardRecord.model_validate({**dict(result.mappings().one()), "card": card.card})

    async def get_card(self, card_id: UUID) -> AgentCardRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM a2a_card
                WHERE tenant_id = :tenant_id AND id = :card_id
                """
            ),
            {"tenant_id": self._tenant_id, "card_id": card_id},
        )
        row = result.mappings().one_or_none()
        return _card(dict(row)) if row is not None else None

    async def list_cards(self) -> Sequence[AgentCardRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM a2a_card
                WHERE tenant_id = :tenant_id
                ORDER BY published_at DESC, id
                """
            ),
            {"tenant_id": self._tenant_id},
        )
        return [_card(dict(row)) for row in result.mappings()]

    async def set_card_status(self, card_id: UUID, status: str) -> AgentCardRecord:
        result = await self._session.execute(
            text(
                """
                UPDATE a2a_card
                SET status = :status
                WHERE tenant_id = :tenant_id AND id = :card_id
                RETURNING *
                """
            ),
            {"tenant_id": self._tenant_id, "card_id": card_id, "status": status},
        )
        return _card(dict(result.mappings().one()))

    async def create_evaluation(
        self,
        evaluation: AgentEvaluationRecord,
    ) -> AgentEvaluationRecord:
        result = await self._session.execute(
            text(
                """
                INSERT INTO agent_evaluation (
                    id, tenant_id, agent_id, definition_id, card_id, passed,
                    checks, threshold, evaluated_by, evaluated_at
                )
                VALUES (
                    :id, :tenant_id, :agent_id, :definition_id, :card_id, :passed,
                    CAST(:checks AS jsonb), :threshold, :evaluated_by, :evaluated_at
                )
                RETURNING *
                """
            ),
            {
                "id": evaluation.id,
                "tenant_id": evaluation.tenant_id,
                "agent_id": evaluation.agent_id,
                "definition_id": evaluation.definition_id,
                "card_id": evaluation.card_id,
                "passed": evaluation.passed,
                "checks": _json(evaluation.checks),
                "threshold": evaluation.threshold,
                "evaluated_by": evaluation.evaluated_by,
                "evaluated_at": evaluation.evaluated_at,
            },
        )
        return _evaluation(dict(result.mappings().one()))

    async def passing_evaluation_for_card(
        self,
        card_id: UUID,
    ) -> AgentEvaluationRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM agent_evaluation
                WHERE tenant_id = :tenant_id
                  AND card_id = :card_id
                  AND passed = true
                ORDER BY evaluated_at DESC, id
                LIMIT 1
                """
            ),
            {"tenant_id": self._tenant_id, "card_id": card_id},
        )
        row = result.mappings().one_or_none()
        return _evaluation(dict(row)) if row is not None else None

    async def existing_delegation(
        self,
        idempotency_key: str,
    ) -> AgentDelegationRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM agent_delegation
                WHERE tenant_id = :tenant_id AND idempotency_key = :idempotency_key
                """
            ),
            {"tenant_id": self._tenant_id, "idempotency_key": idempotency_key},
        )
        row = result.mappings().one_or_none()
        return _delegation(dict(row)) if row is not None else None

    async def create_delegation(
        self,
        delegation: AgentDelegationRecord,
    ) -> AgentDelegationRecord:
        result = await self._session.execute(
            text(
                """
                INSERT INTO agent_delegation (
                    id, tenant_id, card_id, agent_id, definition_id,
                    requester_issuer, requester_subject, capability_id, target_id,
                    idempotency_key, status, request, result, failure,
                    created_at, expires_at, completed_at
                )
                VALUES (
                    :id, :tenant_id, :card_id, :agent_id, :definition_id,
                    :requester_issuer, :requester_subject, :capability_id, :target_id,
                    :idempotency_key, :status, CAST(:request AS jsonb),
                    CAST(:result AS jsonb), CAST(:failure AS jsonb),
                    :created_at, :expires_at, :completed_at
                )
                RETURNING *
                """
            ),
            {
                "id": delegation.id,
                "tenant_id": delegation.tenant_id,
                "card_id": delegation.card_id,
                "agent_id": delegation.agent_id,
                "definition_id": delegation.definition_id,
                "requester_issuer": delegation.requester_issuer,
                "requester_subject": delegation.requester_subject,
                "capability_id": delegation.capability_id,
                "target_id": delegation.target_id,
                "idempotency_key": delegation.idempotency_key,
                "status": delegation.status,
                "request": _json(delegation.request),
                "result": _json(delegation.result) if delegation.result is not None else None,
                "failure": _json(delegation.failure) if delegation.failure is not None else None,
                "created_at": delegation.created_at,
                "expires_at": delegation.expires_at,
                "completed_at": delegation.completed_at,
            },
        )
        return _delegation(dict(result.mappings().one()))

    async def suspend_agent(
        self,
        agent_id: UUID,
        *,
        actor_issuer: str,
        actor_subject: str,
        reason: str,
    ) -> AgentRecord:
        agent_result = await self._session.execute(
            text(
                """
                UPDATE agent
                SET active = false, updated_at = CURRENT_TIMESTAMP
                WHERE tenant_id = :tenant_id AND id = :agent_id
                RETURNING id
                """
            ),
            {"tenant_id": self._tenant_id, "agent_id": agent_id},
        )
        if agent_result.scalar_one_or_none() is None:
            raise LookupError("agent was not found")
        await self._session.execute(
            text(
                """
                UPDATE a2a_card
                SET status = 'suspended'
                WHERE tenant_id = :tenant_id AND agent_id = :agent_id
                  AND status = 'active'
                """
            ),
            {"tenant_id": self._tenant_id, "agent_id": agent_id},
        )
        await self._session.execute(
            text(
                """
                INSERT INTO agent_suspension (
                    id, tenant_id, agent_id, suspended_by_issuer,
                    suspended_by_subject, reason
                )
                VALUES (
                    :id, :tenant_id, :agent_id, :issuer, :subject, :reason
                )
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": self._tenant_id,
                "agent_id": agent_id,
                "issuer": actor_issuer,
                "subject": actor_subject,
                "reason": reason,
            },
        )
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
                    definition.definition ->> 'created_by' AS created_by
                FROM agent
                JOIN agent_definition AS definition
                  ON definition.agent_id = agent.id
                 AND definition.tenant_id = agent.tenant_id
                 AND definition.active = true
                WHERE agent.tenant_id = :tenant_id AND agent.id = :agent_id
                """
            ),
            {"tenant_id": self._tenant_id, "agent_id": agent_id},
        )
        return self._record(dict(result.mappings().one()))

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


def _card(row: dict[str, object]) -> AgentCardRecord:
    return AgentCardRecord.model_validate({**row, "card": _load(row["card"])})


def _evaluation(row: dict[str, object]) -> AgentEvaluationRecord:
    return AgentEvaluationRecord.model_validate({**row, "checks": _load(row["checks"])})


def _delegation(row: dict[str, object]) -> AgentDelegationRecord:
    result = dict(row)
    result["request"] = _load(result["request"])
    result["result"] = _load(result["result"]) if result["result"] is not None else None
    result["failure"] = _load(result["failure"]) if result["failure"] is not None else None
    return AgentDelegationRecord.model_validate(result)


def _load(value: object) -> object:
    return json.loads(value) if isinstance(value, str) else value
