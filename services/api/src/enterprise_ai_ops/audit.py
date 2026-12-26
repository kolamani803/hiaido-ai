import hashlib
import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.resilience.repository import publish_payload


@dataclass(frozen=True, slots=True)
class AuditAppend:
    id: UUID
    tenant_id: UUID
    sequence: int
    event_hash: str


def _digest(data: dict[str, Any]) -> str:
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class AuditWriter:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def append(
        self,
        *,
        tenant_id: str,
        actor_issuer: str,
        actor_subject: str,
        action: str,
        resource_type: str,
        resource_id: str | None,
        outcome: str,
        correlation_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> AuditAppend:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:tenant_id))"),
            {"tenant_id": tenant_id},
        )
        previous = await self._session.scalar(
            text(
                """
                SELECT event_hash
                FROM audit_event
                WHERE tenant_id = :tenant_id
                ORDER BY sequence DESC
                LIMIT 1
                """
            ),
            {"tenant_id": tenant_id},
        )
        safe_metadata = metadata or {}
        event_id = uuid4()
        hash_input = {
            "id": str(event_id),
            "tenant_id": tenant_id,
            "actor_issuer": actor_issuer,
            "actor_subject": actor_subject,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "outcome": outcome,
            "correlation_id": correlation_id,
            "metadata": safe_metadata,
            "previous_hash": previous,
        }
        event_hash = _digest(hash_input)
        row = (
            await self._session.execute(
                text(
                    """
                    INSERT INTO audit_event (
                        id, tenant_id, actor_issuer, actor_subject, action, resource_type,
                        resource_id, outcome, correlation_id, metadata, previous_hash, event_hash
                    )
                    VALUES (
                        :id, :tenant_id, :actor_issuer, :actor_subject, :action, :resource_type,
                        :resource_id, :outcome, :correlation_id, CAST(:metadata AS jsonb),
                        :previous_hash, :event_hash
                    )
                    RETURNING id, tenant_id, sequence, event_hash
                    """
                ),
                {
                    **hash_input,
                    "id": event_id,
                    "metadata": json.dumps(safe_metadata, sort_keys=True, separators=(",", ":")),
                    "event_hash": event_hash,
                },
            )
        ).one()
        payload = publish_payload(
            action=action,
            audit_event_id=UUID(str(row.id)),
            event_hash=str(row.event_hash),
            metadata=safe_metadata,
        )
        await self._session.execute(
            text(
                """
                INSERT INTO audit_outbox (
                    id, tenant_id, audit_event_id, aggregate_type, aggregate_id,
                    event_type, payload, available_at
                )
                VALUES (
                    :id, :tenant_id, :audit_event_id, :aggregate_type, :aggregate_id,
                    :event_type, CAST(:payload AS jsonb), CURRENT_TIMESTAMP
                )
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": tenant_id,
                "audit_event_id": UUID(str(row.id)),
                "aggregate_type": resource_type,
                "aggregate_id": resource_id,
                "event_type": action,
                "payload": json.dumps(payload, sort_keys=True, separators=(",", ":")),
            },
        )
        return AuditAppend(
            id=UUID(str(row.id)),
            tenant_id=UUID(str(row.tenant_id)),
            sequence=int(row.sequence),
            event_hash=str(row.event_hash),
        )
