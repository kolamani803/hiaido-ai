from typing import Annotated, cast
from uuid import UUID

from enterprise_ai_ops_security.identity import RequestIdentity, Role
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.agents.execution import SyntheticReadCapabilityExecutor
from enterprise_ai_ops.agents.repository import PostgresAgentRepository
from enterprise_ai_ops.agents.service import AgentService
from enterprise_ai_ops.api.dependencies import get_request_identity
from enterprise_ai_ops.api.errors import (
    InvalidRequestError,
    PolicyDeniedError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from enterprise_ai_ops.audit import AuditWriter
from enterprise_ai_ops.connectors.repository import PostgresConnectorRepository
from enterprise_ai_ops.graph.adapters import GraphDiscoveryAdapter
from enterprise_ai_ops.graph.repository import PostgresGraphRepository
from enterprise_ai_ops.graph.service import GraphService
from enterprise_ai_ops.investigations.contracts import InvestigationCreate, InvestigationRecord
from enterprise_ai_ops.investigations.repository import PostgresInvestigationRepository
from enterprise_ai_ops.investigations.service import (
    InvestigationNotFoundError,
    InvestigationPolicyError,
    InvestigationService,
)

router = APIRouter(prefix="/api/v1", tags=["investigations"])


async def get_investigation_service(
    request: Request,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
) -> InvestigationService:
    session = getattr(request.state, "database_session", None)
    if not isinstance(session, AsyncSession):
        raise ServiceUnavailableError("Investigation persistence requires a request session.")
    adapters = cast(dict[str, GraphDiscoveryAdapter], request.app.state.graph_adapters)
    return InvestigationService(
        PostgresInvestigationRepository(session, identity.tenant_id),
        GraphService(
            PostgresGraphRepository(session, identity.tenant_id),
            PostgresConnectorRepository(session, identity.tenant_id),
            adapters,
        ),
        AgentService(
            PostgresAgentRepository(session, identity.tenant_id),
            SyntheticReadCapabilityExecutor(),
        ),
    )


def _require_operator(identity: RequestIdentity) -> None:
    try:
        identity.require_role(Role.OPERATOR)
    except PermissionError as exc:
        raise PolicyDeniedError() from exc


async def _audit_and_commit(
    request: Request,
    identity: RequestIdentity,
    *,
    action: str,
    resource_id: str | None,
    outcome: str,
    metadata: dict[str, object],
) -> None:
    session = cast(AsyncSession, request.state.database_session)
    await AuditWriter(session).append(
        tenant_id=identity.tenant_id,
        actor_issuer=identity.principal.issuer,
        actor_subject=identity.principal.subject,
        action=action,
        resource_type="investigation",
        resource_id=resource_id,
        outcome=outcome,
        correlation_id=request.state.correlation_id,
        metadata=metadata,
    )
    transaction = request.state.database_transaction
    if transaction.is_active:
        await transaction.commit()


@router.post("/investigations", response_model=InvestigationRecord, status_code=201)
async def create_investigation(
    request: Request,
    value: InvestigationCreate,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[InvestigationService, Depends(get_investigation_service)],
) -> InvestigationRecord:
    _require_operator(identity)
    try:
        result = await service.create(
            value,
            tenant_id=identity.tenant_id,
            requester_issuer=identity.principal.issuer,
            requester_subject=identity.principal.subject,
        )
    except InvestigationNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    except InvestigationPolicyError as exc:
        raise InvalidRequestError(str(exc)) from exc
    await _audit_and_commit(
        request,
        identity,
        action="investigation.create",
        resource_id=str(result.id),
        outcome="succeeded",
        metadata={
            "scenario_key": result.scenario_key,
            "agent_id": str(result.agent_id),
            "simulation": True,
            "model_call": False,
            "task_count": len(result.tasks),
        },
    )
    return result


@router.get("/investigations", response_model=list[InvestigationRecord])
async def list_investigations(
    request: Request,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[InvestigationService, Depends(get_investigation_service)],
) -> list[InvestigationRecord]:
    result = await service.list()
    await _audit_and_commit(
        request,
        identity,
        action="investigation.list",
        resource_id=None,
        outcome="succeeded",
        metadata={"count": len(result)},
    )
    return result


@router.get("/investigations/{investigation_id}", response_model=InvestigationRecord)
async def get_investigation(
    request: Request,
    investigation_id: UUID,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[InvestigationService, Depends(get_investigation_service)],
) -> InvestigationRecord:
    try:
        result = await service.get(investigation_id)
    except InvestigationNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    await _audit_and_commit(
        request,
        identity,
        action="investigation.read",
        resource_id=str(investigation_id),
        outcome="succeeded",
        metadata={"status": result.status.value},
    )
    return result
