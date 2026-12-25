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
from enterprise_ai_ops.connectors.repository import PostgresConnectorRepository
from enterprise_ai_ops.connectors.service import ConnectorNotFoundError
from enterprise_ai_ops.graph.adapters import GraphDiscoveryAdapter
from enterprise_ai_ops.graph.contracts import (
    GraphIngestRequest,
    GraphIngestResult,
    GraphNeighborResponse,
    GraphResourceRecord,
    RelationStatus,
    ResourceClass,
)
from enterprise_ai_ops.graph.repository import PostgresGraphRepository
from enterprise_ai_ops.graph.service import GraphNotFoundError, GraphService

router = APIRouter(prefix="/api/v1", tags=["graph"])


async def get_graph_service(
    request: Request,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
) -> GraphService:
    session = getattr(request.state, "database_session", None)
    if not isinstance(session, AsyncSession):
        raise ServiceUnavailableError("Graph persistence requires a request database session.")
    adapters = cast(
        Mapping[str, GraphDiscoveryAdapter],
        request.app.state.graph_adapters,
    )
    return GraphService(
        PostgresGraphRepository(session, identity.tenant_id),
        PostgresConnectorRepository(session, identity.tenant_id),
        adapters,
    )


def _require_operator(identity: RequestIdentity) -> None:
    try:
        identity.require_role(Role.OPERATOR)
    except PermissionError as exc:
        raise PolicyDeniedError() from exc


async def _audit_ingest(
    request: Request,
    identity: RequestIdentity,
    result: GraphIngestResult,
) -> None:
    session = cast(AsyncSession, request.state.database_session)
    await AuditWriter(session).append(
        tenant_id=identity.tenant_id,
        actor_issuer=identity.principal.issuer,
        actor_subject=identity.principal.subject,
        action="graph.ingest",
        resource_type="connector",
        resource_id=str(result.connector_id),
        outcome="succeeded",
        correlation_id=request.state.correlation_id,
        metadata={
            "resources_ingested": result.resources_ingested,
            "relationships_ingested": result.relationships_ingested,
            "evidence_ingested": result.evidence_ingested,
        },
    )
    transaction = request.state.database_transaction
    if transaction.is_active:
        await transaction.commit()


@router.post("/graph/ingest", response_model=GraphIngestResult, status_code=201)
async def ingest_graph(
    request: Request,
    value: GraphIngestRequest,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[GraphService, Depends(get_graph_service)],
) -> GraphIngestResult:
    _require_operator(identity)
    try:
        result = await service.ingest(value.connector_id)
    except (ConnectorNotFoundError, GraphNotFoundError) as exc:
        raise ResourceNotFoundError() from exc
    except (PermissionError, TypeError, ValueError) as exc:
        raise InvalidRequestError(str(exc)) from exc
    await _audit_ingest(request, identity, result)
    return result


@router.post(
    "/graph/connectors/{connector_id}/ingest",
    response_model=GraphIngestResult,
    status_code=201,
)
async def ingest_connector_graph(
    request: Request,
    connector_id: UUID,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[GraphService, Depends(get_graph_service)],
) -> GraphIngestResult:
    return await ingest_graph(
        request,
        GraphIngestRequest(connector_id=connector_id),
        identity,
        service,
    )


@router.get("/graph/resources", response_model=list[GraphResourceRecord])
async def list_graph_resources(
    service: Annotated[GraphService, Depends(get_graph_service)],
    connector_id: Annotated[UUID | None, Query()] = None,
    resource_class: Annotated[ResourceClass | None, Query()] = None,
) -> list[GraphResourceRecord]:
    return await service.resources(connector_id, resource_class)


@router.get(
    "/graph/resources/{resource_id}/neighbors",
    response_model=GraphNeighborResponse,
)
async def list_graph_neighbors(
    resource_id: UUID,
    service: Annotated[GraphService, Depends(get_graph_service)],
    depth: Annotated[int, Query(ge=1, le=5)] = 1,
    minimum_confidence: Annotated[float, Query(ge=0.0, le=1.0)] = 0.0,
    relation_status: Annotated[list[RelationStatus] | None, Query()] = None,
) -> GraphNeighborResponse:
    statuses = (
        set(relation_status)
        if relation_status
        else {RelationStatus.CONFIRMED, RelationStatus.INFERRED, RelationStatus.UNKNOWN}
    )
    try:
        return await service.neighbors(
            resource_id,
            depth=depth,
            minimum_confidence=minimum_confidence,
            statuses=statuses,
        )
    except GraphNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc
