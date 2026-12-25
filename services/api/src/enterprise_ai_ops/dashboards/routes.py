from typing import Annotated, cast

from enterprise_ai_ops_security.identity import RequestIdentity, Role
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.api.dependencies import get_request_identity
from enterprise_ai_ops.api.errors import (
    InvalidRequestError,
    PolicyDeniedError,
    ServiceUnavailableError,
)
from enterprise_ai_ops.audit import AuditWriter
from enterprise_ai_ops.dashboards.contracts import DashboardGenerateRequest, DashboardRecord
from enterprise_ai_ops.dashboards.repository import PostgresDashboardRepository
from enterprise_ai_ops.dashboards.service import DashboardPolicyError, DashboardService

router = APIRouter(prefix="/api/v1", tags=["dashboards"])


async def get_dashboard_service(
    request: Request,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
) -> DashboardService:
    session = getattr(request.state, "database_session", None)
    if not isinstance(session, AsyncSession):
        raise ServiceUnavailableError("Dashboard persistence requires a request database session.")
    return DashboardService(PostgresDashboardRepository(session, identity.tenant_id))


def _require_operator(identity: RequestIdentity) -> None:
    try:
        identity.require_role(Role.OPERATOR)
    except PermissionError as exc:
        raise PolicyDeniedError() from exc


@router.post("/dashboards/generate", response_model=DashboardRecord, status_code=201)
async def generate_dashboard(
    request: Request,
    value: DashboardGenerateRequest,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[DashboardService, Depends(get_dashboard_service)],
) -> DashboardRecord:
    _require_operator(identity)
    try:
        dashboard = await service.generate(
            value,
            tenant_id=identity.tenant_id,
            generated_by=f"{identity.principal.issuer}:{identity.principal.subject}",
        )
    except DashboardPolicyError as exc:
        raise InvalidRequestError(str(exc)) from exc
    session = cast(AsyncSession, request.state.database_session)
    await AuditWriter(session).append(
        tenant_id=identity.tenant_id,
        actor_issuer=identity.principal.issuer,
        actor_subject=identity.principal.subject,
        action="dashboard.generate",
        resource_type="dashboard",
        resource_id=str(dashboard.id),
        outcome="succeeded",
        correlation_id=request.state.correlation_id,
        metadata={
            "version": dashboard.version,
            "panel_count": len(dashboard.definition.panels),
            "simulation": dashboard.simulation,
        },
    )
    transaction = request.state.database_transaction
    if transaction.is_active:
        await transaction.commit()
    return dashboard


@router.get("/dashboards", response_model=list[DashboardRecord])
async def list_dashboards(
    service: Annotated[DashboardService, Depends(get_dashboard_service)],
) -> list[DashboardRecord]:
    return await service.list_dashboards()
