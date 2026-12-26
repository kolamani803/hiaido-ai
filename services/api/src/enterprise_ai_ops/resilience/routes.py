from typing import Annotated

from enterprise_ai_ops_security.identity import RequestIdentity, Role
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.api.dependencies import get_request_identity
from enterprise_ai_ops.api.errors import PolicyDeniedError, ServiceUnavailableError
from enterprise_ai_ops.resilience.contracts import (
    OutboxDispatchRequest,
    OutboxDispatchResult,
    OutboxRecord,
)
from enterprise_ai_ops.resilience.repository import OutboxRepository

router = APIRouter(prefix="/api/v1", tags=["resilience"])


def _repository(request: Request, identity: RequestIdentity) -> OutboxRepository:
    session = getattr(request.state, "database_session", None)
    if not isinstance(session, AsyncSession):
        raise ServiceUnavailableError("Outbox persistence requires a request session.")
    return OutboxRepository(session, identity.tenant_id)


def _require_operator(identity: RequestIdentity) -> None:
    try:
        identity.require_role(Role.OPERATOR)
    except PermissionError as exc:
        raise PolicyDeniedError() from exc


@router.get("/outbox", response_model=list[OutboxRecord])
async def list_outbox(
    request: Request,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
) -> list[OutboxRecord]:
    _require_operator(identity)
    repository = _repository(request, identity)
    records = await repository.list()
    transaction = request.state.database_transaction
    if transaction.is_active:
        await transaction.commit()
    return records


@router.post("/outbox/dispatch", response_model=OutboxDispatchResult)
async def dispatch_outbox(
    request: Request,
    value: OutboxDispatchRequest,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
) -> OutboxDispatchResult:
    _require_operator(identity)
    repository = _repository(request, identity)
    result = await repository.dispatch(limit=value.limit)
    transaction = request.state.database_transaction
    if transaction.is_active:
        await transaction.commit()
    return result
