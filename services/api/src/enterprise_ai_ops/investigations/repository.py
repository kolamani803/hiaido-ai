import json
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.connectors.contracts import JsonObject
from enterprise_ai_ops.investigations.contracts import (
    EvidenceReference,
    InvestigationChecks,
    InvestigationCreate,
    InvestigationFinding,
    InvestigationPlan,
    InvestigationRecord,
    InvestigationStatus,
    InvestigationTaskRecord,
)


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class InvestigationRepository(Protocol):
    async def create(
        self,
        request: InvestigationCreate,
        *,
        resource_id: UUID,
        agent_id: UUID,
        agent_definition_id: UUID,
        requester_issuer: str,
        requester_subject: str,
        plan: InvestigationPlan,
    ) -> InvestigationRecord: ...

    async def add_task(
        self,
        investigation_id: UUID,
        *,
        task_type: str,
        domain: str,
        capability_id: UUID | None,
        status: str,
        evidence_refs: Sequence[str],
        evidence: JsonObject,
        error: str | None,
    ) -> InvestigationTaskRecord: ...

    async def complete(
        self,
        investigation_id: UUID,
        *,
        evidence_refs: Sequence[EvidenceReference],
        findings: Sequence[InvestigationFinding],
        confidence: float,
        confidence_reason: str,
        checks: InvestigationChecks,
        status: InvestigationStatus,
    ) -> InvestigationRecord: ...

    async def get(self, investigation_id: UUID) -> InvestigationRecord | None: ...

    async def list(self) -> list[InvestigationRecord]: ...


class PostgresInvestigationRepository:
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        self._session = session
        self._tenant_id = tenant_id

    async def create(
        self,
        request: InvestigationCreate,
        *,
        resource_id: UUID,
        agent_id: UUID,
        agent_definition_id: UUID,
        requester_issuer: str,
        requester_subject: str,
        plan: InvestigationPlan,
    ) -> InvestigationRecord:
        result = await self._session.execute(
            text(
                """
                INSERT INTO investigation (
                    id, tenant_id, connector_id, resource_id, agent_id, agent_definition_id,
                    requester_issuer, requester_subject, query, scenario_key, plan
                )
                VALUES (
                    :id, :tenant_id, :connector_id, :resource_id, :agent_id,
                    :agent_definition_id, :requester_issuer, :requester_subject,
                    :query, :scenario_key, CAST(:plan AS jsonb)
                )
                RETURNING *
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": self._tenant_id,
                "connector_id": request.connector_id,
                "resource_id": resource_id,
                "agent_id": agent_id,
                "agent_definition_id": agent_definition_id,
                "requester_issuer": requester_issuer,
                "requester_subject": requester_subject,
                "query": request.query,
                "scenario_key": plan.scenario_key,
                "plan": _json(plan.model_dump(mode="json")),
            },
        )
        row = dict(result.mappings().one())
        return await self._record(row)

    async def add_task(
        self,
        investigation_id: UUID,
        *,
        task_type: str,
        domain: str,
        capability_id: UUID | None,
        status: str,
        evidence_refs: Sequence[str],
        evidence: JsonObject,
        error: str | None,
    ) -> InvestigationTaskRecord:
        result = await self._session.execute(
            text(
                """
                INSERT INTO investigation_task (
                    id, tenant_id, investigation_id, task_type, domain, capability_id,
                    status, evidence_refs, evidence, error, completed_at
                )
                VALUES (
                    :id, :tenant_id, :investigation_id, :task_type, :domain,
                    CAST(:capability_id AS uuid), :status, CAST(:evidence_refs AS jsonb),
                    CAST(:evidence AS jsonb), :error, CURRENT_TIMESTAMP
                )
                RETURNING *
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": self._tenant_id,
                "investigation_id": investigation_id,
                "task_type": task_type,
                "domain": domain,
                "capability_id": capability_id,
                "status": status,
                "evidence_refs": _json(list(evidence_refs)),
                "evidence": _json(evidence),
                "error": error,
            },
        )
        return _task(dict(result.mappings().one()))

    async def complete(
        self,
        investigation_id: UUID,
        *,
        evidence_refs: Sequence[EvidenceReference],
        findings: Sequence[InvestigationFinding],
        confidence: float,
        confidence_reason: str,
        checks: InvestigationChecks,
        status: InvestigationStatus,
    ) -> InvestigationRecord:
        await self._session.execute(
            text(
                """
                UPDATE investigation
                SET status = :status,
                    evidence_refs = CAST(:evidence_refs AS jsonb),
                    findings = CAST(:findings AS jsonb),
                    confidence = :confidence,
                    confidence_reason = :confidence_reason,
                    checks = CAST(:checks AS jsonb),
                    completed_at = CURRENT_TIMESTAMP
                WHERE tenant_id = :tenant_id AND id = :investigation_id
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "investigation_id": investigation_id,
                "status": status.value,
                "evidence_refs": _json([item.model_dump(mode="json") for item in evidence_refs]),
                "findings": _json([item.model_dump(mode="json") for item in findings]),
                "confidence": confidence,
                "confidence_reason": confidence_reason,
                "checks": _json(checks.model_dump(mode="json")),
            },
        )
        record = await self.get(investigation_id)
        if record is None:
            raise LookupError("investigation was not found")
        return record

    async def get(self, investigation_id: UUID) -> InvestigationRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM investigation
                WHERE tenant_id = :tenant_id AND id = :investigation_id
                """
            ),
            {"tenant_id": self._tenant_id, "investigation_id": investigation_id},
        )
        row = result.mappings().one_or_none()
        return await self._record(dict(row)) if row is not None else None

    async def list(self) -> list[InvestigationRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM investigation
                WHERE tenant_id = :tenant_id
                ORDER BY created_at DESC, id
                """
            ),
            {"tenant_id": self._tenant_id},
        )
        records = []
        for row in result.mappings():
            records.append(await self._record(dict(row)))
        return records

    async def _record(self, row: dict[str, object]) -> InvestigationRecord:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM investigation_task
                WHERE tenant_id = :tenant_id AND investigation_id = :investigation_id
                ORDER BY created_at, id
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "investigation_id": row["id"],
            },
        )
        tasks = [_task(dict(item)) for item in result.mappings()]
        parsed = {
            **row,
            "plan": _load(row["plan"]),
            "evidence_refs": _load(row["evidence_refs"]),
            "findings": _load(row["findings"]),
            "checks": _load(row["checks"]),
            "tasks": tasks,
        }
        return InvestigationRecord.model_validate(parsed)


def _task(row: dict[str, object]) -> InvestigationTaskRecord:
    return InvestigationTaskRecord.model_validate(
        {
            **row,
            "evidence_refs": _load(row["evidence_refs"]),
            "evidence": _load(row["evidence"]),
        }
    )


def _load(value: object) -> object:
    return json.loads(value) if isinstance(value, str) else value
