import hashlib
import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.connectors.contracts import JsonObject
from enterprise_ai_ops.resilience.contracts import (
    OutboxDispatchResult,
    OutboxRecord,
)


class OutboxRepository:
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        self._session = session
        self._tenant_id = tenant_id

    async def list(self, limit: int = 100) -> list[OutboxRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM audit_outbox
                WHERE tenant_id = :tenant_id
                ORDER BY created_at, id
                LIMIT :limit
                """
            ),
            {"tenant_id": self._tenant_id, "limit": limit},
        )
        return [_record(dict(row)) for row in result.mappings()]

    async def dispatch(
        self,
        *,
        limit: int,
        injected_failure_ids: set[UUID] | None = None,
    ) -> OutboxDispatchResult:
        selected = await self._session.execute(
            text(
                """
                SELECT * FROM audit_outbox
                WHERE tenant_id = :tenant_id
                  AND status IN ('pending', 'retry')
                  AND available_at <= CURRENT_TIMESTAMP
                ORDER BY available_at, created_at, id
                LIMIT :limit
                FOR UPDATE SKIP LOCKED
                """
            ),
            {"tenant_id": self._tenant_id, "limit": limit},
        )
        records = [_record(dict(row)) for row in selected.mappings()]
        delivered = 0
        retried = 0
        dead_lettered = 0
        failure_ids = injected_failure_ids or set()
        for record in records:
            if record.id in failure_ids:
                attempts = record.attempts + 1
                dead = attempts >= record.max_attempts
                await self._session.execute(
                    text(
                        """
                        UPDATE audit_outbox
                        SET status = :status,
                            attempts = :attempts,
                            available_at = CURRENT_TIMESTAMP + INTERVAL '30 seconds',
                            locked_at = NULL,
                            last_error = 'injected_simulation_delivery_failure'
                        WHERE tenant_id = :tenant_id AND id = :id
                        """
                    ),
                    {
                        "tenant_id": self._tenant_id,
                        "id": record.id,
                        "attempts": attempts,
                        "status": "dead_letter" if dead else "retry",
                    },
                )
                if dead:
                    dead_lettered += 1
                else:
                    retried += 1
                continue
            receipt = hashlib.sha256(
                json.dumps(record.payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            await self._session.execute(
                text(
                    """
                    UPDATE audit_outbox
                    SET status = 'delivered',
                        attempts = attempts + 1,
                        delivered_at = CURRENT_TIMESTAMP,
                        locked_at = NULL,
                        delivery_receipt = :receipt,
                        last_error = NULL
                    WHERE tenant_id = :tenant_id AND id = :id
                    """
                ),
                {"tenant_id": self._tenant_id, "id": record.id, "receipt": receipt},
            )
            delivered += 1
        return OutboxDispatchResult(
            delivered=delivered,
            retried=retried,
            dead_lettered=dead_lettered,
            selected=len(records),
        )


def _record(row: dict[str, object]) -> OutboxRecord:
    payload = row["payload"]
    if isinstance(payload, str):
        payload = json.loads(payload)
    if not isinstance(payload, dict):
        raise TypeError("outbox payload must be an object")
    return OutboxRecord.model_validate(
        {
            **row,
            "payload": payload,
        }
    )


def publish_payload(
    *,
    action: str,
    audit_event_id: UUID,
    event_hash: str,
    metadata: JsonObject,
) -> JsonObject:
    return {
        "schema_version": 1,
        "action": action,
        "audit_event_id": str(audit_event_id),
        "event_hash": event_hash,
        "metadata": metadata,
        "simulation": True,
    }
