import logging
import time
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import jwt
from enterprise_ai_ops_security.identity import RequestIdentity, Role
from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from starlette.responses import Response
from starlette.staticfiles import StaticFiles

from enterprise_ai_ops.agents.routes import router as agent_router
from enterprise_ai_ops.api.auth import TokenVerifier, create_token_verifier
from enterprise_ai_ops.api.config import Environment, Settings, get_settings
from enterprise_ai_ops.api.context import RequestContext
from enterprise_ai_ops.api.dependencies import get_request_identity
from enterprise_ai_ops.api.errors import ServiceUnavailableError, install_error_handlers
from enterprise_ai_ops.api.repository import MembershipRepository
from enterprise_ai_ops.audit import AuditWriter
from enterprise_ai_ops.connectors.adapters import (
    ConnectorAdapter,
    synthetic_adapter_registry,
)
from enterprise_ai_ops.connectors.routes import router as connector_router
from enterprise_ai_ops.dashboards.routes import router as dashboard_router
from enterprise_ai_ops.graph.adapters import (
    GraphDiscoveryAdapter,
    synthetic_graph_adapter_registry,
)
from enterprise_ai_ops.graph.routes import router as graph_router
from enterprise_ai_ops.investigations.routes import router as investigation_router
from enterprise_ai_ops.workflows.adapters import (
    SimulationRemediationAdapter,
    synthetic_remediation_adapter_registry,
)
from enterprise_ai_ops.workflows.routes import router as workflow_router

ReadyCheck = Callable[[], Awaitable[None]]
logger = logging.getLogger(__name__)


class MembershipResponse(BaseModel):
    tenant_id: str
    roles: list[Role]


class MeResponse(BaseModel):
    subject: str
    issuer: str
    selected_tenant_id: str
    roles: list[Role]
    authorized_memberships: list[MembershipResponse]


class StatusResponse(BaseModel):
    status: str


class DemoSessionResponse(BaseModel):
    tenant_id: str
    requester_token: str
    approver_token: str
    expires_in_seconds: int
    simulation_only: bool


DEMO_TENANT_ID = "c68f110a-94da-5bef-a0a4-93640e1820ff"
DEMO_TOKEN_TTL_SECONDS = 1800


def _correlation_id(request: Request) -> str:
    supplied = request.headers.get("X-Correlation-Id")
    if supplied:
        try:
            return str(uuid.UUID(supplied))
        except ValueError:
            pass
    return str(uuid.uuid4())


def create_app(
    settings: Settings | None = None,
    *,
    unit_membership_repository: MembershipRepository | None = None,
    token_verifier: TokenVerifier | None = None,
    ready_check: ReadyCheck | None = None,
    connector_adapters: Mapping[str, ConnectorAdapter] | None = None,
    graph_adapters: Mapping[str, GraphDiscoveryAdapter] | None = None,
    remediation_adapters: Mapping[str, SimulationRemediationAdapter] | None = None,
) -> FastAPI:
    configured = settings or get_settings()
    engine: AsyncEngine | None = None
    session_factory: async_sessionmaker[AsyncSession] | None = None

    if unit_membership_repository is None:
        engine = create_async_engine(configured.database_url, pool_pre_ping=True)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def database_ready() -> None:
        if ready_check is not None:
            await ready_check()
            return
        if engine is None:
            return
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        yield
        if engine is not None:
            await engine.dispose()

    app = FastAPI(
        title="Enterprise AI Operations API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.unit_membership_repository = unit_membership_repository
    app.state.database_session_factory = session_factory
    app.state.token_verifier = token_verifier or create_token_verifier(configured)
    app.state.settings = configured
    app.state.connector_adapters = connector_adapters or synthetic_adapter_registry()
    app.state.graph_adapters = graph_adapters or synthetic_graph_adapter_registry()
    app.state.remediation_adapters = (
        remediation_adapters or synthetic_remediation_adapter_registry()
    )
    install_error_handlers(app)
    prototype_dir = Path(__file__).resolve().parents[5] / "prototypes"
    if configured.environment is not Environment.PRODUCTION and prototype_dir.is_dir():
        app.mount("/ui", StaticFiles(directory=prototype_dir, html=True), name="ui")
    app.include_router(connector_router)
    app.include_router(graph_router)
    app.include_router(agent_router)
    app.include_router(dashboard_router)
    app.include_router(investigation_router)
    app.include_router(workflow_router)

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        correlation_id = _correlation_id(request)
        request.state.correlation_id = correlation_id
        request.state.request_context = RequestContext(
            correlation_id=correlation_id,
            method=request.method,
            path=request.url.path,
        )
        response = await call_next(request)
        response.headers["X-Correlation-Id"] = correlation_id
        return response

    @app.get("/api/v1/auth/me", response_model=MeResponse)
    async def get_me(
        request: Request,
        identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    ) -> MeResponse:
        principal = identity.principal
        memberships = sorted(
            (
                MembershipResponse(
                    tenant_id=membership.tenant_id,
                    roles=sorted(membership.roles, key=lambda role: role.value),
                )
                for membership in principal.memberships.values()
            ),
            key=lambda membership: membership.tenant_id,
        )
        response = MeResponse(
            subject=principal.subject,
            issuer=principal.issuer,
            selected_tenant_id=identity.tenant_id,
            roles=sorted(identity.tenant.roles, key=lambda role: role.value),
            authorized_memberships=memberships,
        )
        session = getattr(request.state, "database_session", None)
        transaction = getattr(request.state, "database_transaction", None)
        if session is not None and transaction is not None:
            await AuditWriter(session).append(
                tenant_id=identity.tenant_id,
                actor_issuer=principal.issuer,
                actor_subject=principal.subject,
                action="identity.session.read",
                resource_type="identity",
                resource_id=principal.subject,
                outcome="succeeded",
                correlation_id=request.state.correlation_id,
                metadata={"selected_tenant_id": identity.tenant_id},
            )
            await transaction.commit()
        return response

    @app.get("/health/live", response_model=StatusResponse)
    async def live() -> StatusResponse:
        return StatusResponse(status="ok")

    @app.get("/api/v1/demo/session", response_model=DemoSessionResponse)
    async def demo_session() -> DemoSessionResponse:
        if configured.environment is not Environment.PREVIEW:
            raise HTTPException(status_code=404)
        secret = configured.jwt_secret_key
        if secret is None:
            raise ServiceUnavailableError("Preview authentication is unavailable.")
        now = int(time.time())

        def token(subject: str) -> str:
            return jwt.encode(
                {
                    "iss": configured.jwt_local_issuer,
                    "sub": subject,
                    "aud": configured.jwt_local_audience,
                    "iat": now,
                    "exp": now + DEMO_TOKEN_TTL_SECONDS,
                },
                secret.get_secret_value(),
                algorithm="HS256",
            )

        return DemoSessionResponse(
            tenant_id=DEMO_TENANT_ID,
            requester_token=token("demo-operator"),
            approver_token=token("demo-approver"),
            expires_in_seconds=DEMO_TOKEN_TTL_SECONDS,
            simulation_only=True,
        )

    @app.get("/health/ready", response_model=StatusResponse)
    async def ready() -> StatusResponse:
        try:
            await database_ready()
        except (OSError, SQLAlchemyError, TimeoutError) as exc:
            logger.warning("Database readiness check failed", exc_info=exc)
            raise ServiceUnavailableError() from exc
        return StatusResponse(status="ready")

    return app


app = create_app()
