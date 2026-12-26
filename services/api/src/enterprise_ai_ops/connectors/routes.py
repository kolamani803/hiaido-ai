from collections.abc import Mapping
from typing import Annotated, cast
from uuid import UUID

from enterprise_ai_ops_security.identity import RequestIdentity, Role
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.api.dependencies import get_request_identity
from enterprise_ai_ops.api.errors import (
    InvalidRequestError,
    PolicyDeniedError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from enterprise_ai_ops.audit import AuditWriter
from enterprise_ai_ops.connectors.adapters import ConnectorAdapter
from enterprise_ai_ops.connectors.contracts import (
    CapabilityRecord,
    ConnectorCreate,
    ConnectorRecord,
    DiscoveryRunRecord,
    ExecutionTargetRecord,
    ReviewRequest,
    TargetOnboardingRequest,
)
from enterprise_ai_ops.connectors.repository import PostgresConnectorRepository
from enterprise_ai_ops.connectors.service import (
    ConnectorConflictError,
    ConnectorNotFoundError,
    ConnectorService,
)

router = APIRouter(prefix="/api/v1", tags=["connectors"])


async def get_connector_service(
    request: Request,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
) -> ConnectorService:
    session = getattr(request.state, "database_session", None)
    if not isinstance(session, AsyncSession):
        raise ServiceUnavailableError("Connector persistence requires a request database session.")
    adapters = cast(Mapping[str, ConnectorAdapter], request.app.state.connector_adapters)
    repository = PostgresConnectorRepository(session, identity.tenant_id)
    return ConnectorService(repository, adapters)


def _require_role(identity: RequestIdentity, role: Role) -> None:
    try:
        identity.require_role(role)
    except PermissionError as exc:
        raise PolicyDeniedError() from exc


async def _audit(
    request: Request,
    identity: RequestIdentity,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None,
    outcome: str,
    metadata: dict[str, object] | None = None,
) -> None:
    session = cast(AsyncSession, request.state.database_session)
    await AuditWriter(session).append(
        tenant_id=identity.tenant_id,
        actor_issuer=identity.principal.issuer,
        actor_subject=identity.principal.subject,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        correlation_id=request.state.correlation_id,
        metadata=metadata,
    )


async def _commit(request: Request) -> None:
    transaction = request.state.database_transaction
    if transaction.is_active:
        await transaction.commit()


@router.post("/connectors", response_model=ConnectorRecord, status_code=201)
async def create_connector(
    request: Request,
    value: ConnectorCreate,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> ConnectorRecord:
    _require_role(identity, Role.OPERATOR)
    try:
        connector = await service.create(value)
    except (ValueError, TypeError) as exc:
        raise InvalidRequestError(str(exc)) from exc
    await _audit(
        request,
        identity,
        action="connector.create",
        resource_type="connector",
        resource_id=str(connector.id),
        outcome="succeeded",
        metadata={"adapter_key": connector.adapter_key, "simulation": connector.simulation},
    )
    await _commit(request)
    return connector


@router.get("/connectors", response_model=list[ConnectorRecord])
async def list_connectors(
    service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> list[ConnectorRecord]:
    return await service.list_connectors()


@router.post(
    "/connectors/{connector_id}/discoveries",
    response_model=DiscoveryRunRecord,
    status_code=201,
)
async def discover_connector(
    request: Request,
    connector_id: UUID,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> DiscoveryRunRecord:
    _require_role(identity, Role.OPERATOR)
    try:
        run = await service.discover(connector_id)
    except ConnectorNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    except ConnectorConflictError as exc:
        raise InvalidRequestError(str(exc)) from exc
    await _audit(
        request,
        identity,
        action="connector.discover",
        resource_type="connector",
        resource_id=str(connector_id),
        outcome="failed" if run.status.value == "failed" else "succeeded",
        metadata={
            "discovery_run_id": str(run.id),
            "manifest_version": run.manifest_version,
            "fingerprint": run.fingerprint,
            "error": run.error,
        },
    )
    await _commit(request)
    return run


@router.get(
    "/connectors/{connector_id}/targets",
    response_model=list[ExecutionTargetRecord],
)
async def list_targets(
    connector_id: UUID,
    service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> list[ExecutionTargetRecord]:
    try:
        return await service.targets(connector_id)
    except ConnectorNotFoundError as exc:
        raise ResourceNotFoundError() from exc


@router.post(
    "/connectors/{connector_id}/targets/{target_id}/onboarding",
    response_model=ExecutionTargetRecord,
)
async def onboard_target(
    request: Request,
    connector_id: UUID,
    target_id: UUID,
    value: TargetOnboardingRequest,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> ExecutionTargetRecord:
    _require_role(identity, Role.APPROVER)
    try:
        target = await service.onboard_target(
            connector_id,
            target_id,
            value,
            f"{identity.principal.issuer}:{identity.principal.subject}",
        )
    except ConnectorNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    except ConnectorConflictError as exc:
        raise InvalidRequestError(str(exc)) from exc
    await _audit(
        request,
        identity,
        action="target.onboard",
        resource_type="execution_target",
        resource_id=str(target_id),
        outcome="succeeded",
        metadata={
            "connector_id": str(connector_id),
            "approved": value.approved,
            "onboarding_status": target.onboarding_status.value,
            "auth_revision": target.auth_revision,
            "reason": value.reason,
        },
    )
    await _commit(request)
    return target


@router.get("/capabilities", response_model=list[CapabilityRecord])
async def list_capabilities(
    service: Annotated[ConnectorService, Depends(get_connector_service)],
    connector_id: Annotated[UUID | None, Query()] = None,
) -> list[CapabilityRecord]:
    return await service.capabilities(connector_id)


@router.post(
    "/capabilities/{capability_id}/review",
    response_model=CapabilityRecord,
)
async def review_capability(
    request: Request,
    capability_id: UUID,
    value: ReviewRequest,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> CapabilityRecord:
    _require_role(identity, Role.APPROVER)
    try:
        capability = await service.review(
            capability_id,
            value,
            f"{identity.principal.issuer}:{identity.principal.subject}",
        )
    except ConnectorNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    await _audit(
        request,
        identity,
        action="capability.review",
        resource_type="capability",
        resource_id=str(capability_id),
        outcome="succeeded",
        metadata={
            "approved": value.approved,
            "enabled": capability.enabled,
            "reason": value.reason,
        },
    )
    await _commit(request)
    return capability
