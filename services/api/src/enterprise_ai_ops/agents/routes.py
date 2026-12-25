from typing import Annotated, cast
from uuid import UUID

from enterprise_ai_ops_security.identity import RequestIdentity, Role
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.agents.contracts import (
    AgentBuildRequest,
    AgentExecuteRequest,
    AgentExecutionResult,
    AgentRecord,
)
from enterprise_ai_ops.agents.execution import SyntheticReadCapabilityExecutor
from enterprise_ai_ops.agents.repository import PostgresAgentRepository
from enterprise_ai_ops.agents.service import (
    AgentNotFoundError,
    AgentPolicyError,
    AgentService,
)
from enterprise_ai_ops.api.dependencies import get_request_identity
from enterprise_ai_ops.api.errors import (
    InvalidRequestError,
    PolicyDeniedError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from enterprise_ai_ops.audit import AuditWriter

router = APIRouter(prefix="/api/v1", tags=["agents"])


async def get_agent_service(
    request: Request,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
) -> AgentService:
    session = getattr(request.state, "database_session", None)
    if not isinstance(session, AsyncSession):
        raise ServiceUnavailableError("Agent persistence requires a request database session.")
    return AgentService(
        PostgresAgentRepository(session, identity.tenant_id),
        SyntheticReadCapabilityExecutor(),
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
    resource_id: str,
    metadata: dict[str, object],
) -> None:
    session = cast(AsyncSession, request.state.database_session)
    await AuditWriter(session).append(
        tenant_id=identity.tenant_id,
        actor_issuer=identity.principal.issuer,
        actor_subject=identity.principal.subject,
        action=action,
        resource_type="agent",
        resource_id=resource_id,
        outcome="succeeded",
        correlation_id=request.state.correlation_id,
        metadata=metadata,
    )
    transaction = request.state.database_transaction
    if transaction.is_active:
        await transaction.commit()


@router.post("/agents/build", response_model=AgentRecord, status_code=201)
async def build_agent(
    request: Request,
    value: AgentBuildRequest,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[AgentService, Depends(get_agent_service)],
) -> AgentRecord:
    _require_operator(identity)
    try:
        agent = await service.build(
            value,
            f"{identity.principal.issuer}:{identity.principal.subject}",
            tenant_id=identity.tenant_id,
        )
    except AgentPolicyError as exc:
        raise InvalidRequestError(str(exc)) from exc
    await _audit_and_commit(
        request,
        identity,
        action="agent.build",
        resource_id=str(agent.id),
        metadata={
            "definition_id": str(agent.definition_id),
            "definition_version": agent.definition_version,
            "capability_ids": [str(value) for value in agent.definition.capability_ids],
        },
    )
    return agent


@router.get("/agents", response_model=list[AgentRecord])
async def list_agents(
    service: Annotated[AgentService, Depends(get_agent_service)],
) -> list[AgentRecord]:
    return await service.list()


@router.post("/agents/{agent_id}/execute", response_model=AgentExecutionResult)
async def execute_agent(
    request: Request,
    agent_id: UUID,
    value: AgentExecuteRequest,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[AgentService, Depends(get_agent_service)],
) -> AgentExecutionResult:
    _require_operator(identity)
    try:
        result = await service.execute(agent_id, value, tenant_id=identity.tenant_id)
    except AgentNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    except (AgentPolicyError, PermissionError) as exc:
        raise PolicyDeniedError() from exc
    await _audit_and_commit(
        request,
        identity,
        action="agent.execute",
        resource_id=str(agent_id),
        metadata={
            "definition_id": str(result.definition_id),
            "capability_id": str(result.evidence.capability_id),
            "simulation": result.evidence.provenance["simulation"],
            "model_call": False,
        },
    )
    return result
