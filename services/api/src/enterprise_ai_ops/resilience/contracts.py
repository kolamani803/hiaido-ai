from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from enterprise_ai_ops.connectors.contracts import JsonObject


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OutboxRecord(StrictModel):
    id: UUID
    tenant_id: UUID
    audit_event_id: UUID
    aggregate_type: str
    aggregate_id: str | None
    event_type: str
    payload: JsonObject
    status: str
    attempts: int
    max_attempts: int
    available_at: datetime
    locked_at: datetime | None
    delivered_at: datetime | None
    created_at: datetime
    last_error: str | None
    delivery_receipt: str | None


class OutboxDispatchRequest(StrictModel):
    limit: Annotated[int, Field(ge=1, le=50)] = 20


class OutboxDispatchResult(StrictModel):
    delivered: int
    retried: int
    dead_lettered: int
    selected: int
