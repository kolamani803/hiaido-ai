import asyncio
import json
import os
import time
from uuid import NAMESPACE_URL, uuid5

import jwt
from enterprise_ai_ops_security.tenant_context import TenantContextProof
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from enterprise_ai_ops.agents.contracts import AgentBuildRequest
from enterprise_ai_ops.agents.execution import SyntheticReadCapabilityExecutor
from enterprise_ai_ops.agents.repository import PostgresAgentRepository
from enterprise_ai_ops.agents.service import AgentService
from enterprise_ai_ops.connectors.adapters import (
    MCPCompatibleInProcessAdapter,
    SyntheticInProcessServer,
)
from enterprise_ai_ops.connectors.contracts import (
    ConnectorCreate,
    ConnectorTransport,
    Operation,
    ReviewRequest,
    TargetOnboardingRequest,
    TargetOnboardingStatus,
)
from enterprise_ai_ops.connectors.repository import PostgresConnectorRepository
from enterprise_ai_ops.connectors.service import ConnectorService
from enterprise_ai_ops.dashboards.contracts import DashboardGenerateRequest
from enterprise_ai_ops.dashboards.repository import PostgresDashboardRepository
from enterprise_ai_ops.dashboards.service import DashboardService
from enterprise_ai_ops.graph.adapters import SyntheticGraphAdapter
from enterprise_ai_ops.graph.repository import PostgresGraphRepository
from enterprise_ai_ops.graph.service import GraphService

DEMO_TENANT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:demo-organization")


async def _set_context(session: AsyncSession, context_key: str) -> None:
    proof = TenantContextProof.create(str(DEMO_TENANT), context_key)
    await session.execute(
        text("SELECT set_config('app.tenant_context', :proof, true)"),
        {"proof": proof.serialize()},
    )


async def _bootstrap() -> dict[str, str]:
    database_url = os.environ.get("DATABASE_URL")
    context_key = os.environ.get("TENANT_CONTEXT_KEY")
    if not database_url or not context_key:
        raise RuntimeError("DATABASE_URL and TENANT_CONTEXT_KEY are required")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions() as session:
            async with session.begin():
                await _set_context(session, context_key)
                connector_repository = PostgresConnectorRepository(session, str(DEMO_TENANT))
                adapters = {
                    "synthetic": MCPCompatibleInProcessAdapter(
                        SyntheticInProcessServer(),
                        simulation_only=True,
                    )
                }
                connectors = ConnectorService(connector_repository, adapters)
                connector = next(
                    (
                        existing
                        for existing in await connectors.list_connectors()
                        if existing.name == "m1-command-center-preview"
                    ),
                    None,
                )
                if connector is None:
                    connector = await connectors.create(
                        ConnectorCreate(
                            name="m1-command-center-preview",
                            environment="demo-environment",
                            simulation=True,
                            transport=ConnectorTransport.IN_PROCESS,
                            adapter_key="synthetic",
                        )
                    )
                await connectors.discover(connector.id)
                targets = await connectors.targets(connector.id)
                for target in targets:
                    credential_ref = (
                        f"secret-manager://simulation/{connector.id}/{target.target_key}"
                    )
                    if (
                        target.onboarding_status is not TargetOnboardingStatus.READY
                        or target.credential_ref != credential_ref
                    ):
                        await connectors.onboard_target(
                            connector.id,
                            target.id,
                            TargetOnboardingRequest(
                                approved=True,
                                credential_ref=credential_ref,
                                reason="M1 deterministic synthetic target",
                            ),
                            "demo:seed",
                        )
                reads = [
                    capability
                    for capability in await connectors.capabilities(connector.id)
                    if capability.operation is Operation.READ
                ]
                for capability in reads:
                    await connectors.review(
                        capability.id,
                        ReviewRequest(approved=True),
                        "demo:seed",
                    )
                await GraphService(
                    PostgresGraphRepository(session, str(DEMO_TENANT)),
                    connector_repository,
                    {"synthetic": SyntheticGraphAdapter()},
                ).ingest(connector.id)
                agent = await AgentService(
                    PostgresAgentRepository(session, str(DEMO_TENANT)),
                    SyntheticReadCapabilityExecutor(),
                ).build(
                    AgentBuildRequest(
                        name="m1-read-agent-preview",
                        capability_ids=[capability.id for capability in reads],
                    ),
                    "demo:seed",
                    tenant_id=str(DEMO_TENANT),
                )
                dashboard = await DashboardService(
                    PostgresDashboardRepository(session, str(DEMO_TENANT))
                ).generate(
                    DashboardGenerateRequest(
                        name="m1-operations-preview",
                        capability_ids=[capability.id for capability in reads],
                    ),
                    tenant_id=str(DEMO_TENANT),
                    generated_by="demo:seed",
                )
                return {
                    "tenant_id": str(DEMO_TENANT),
                    "connector_id": str(connector.id),
                    "agent_id": str(agent.id),
                    "dashboard_id": str(dashboard.id),
                }
    finally:
        await engine.dispose()


def _token(subject: str) -> str:
    secret = os.environ.get("JWT_SECRET_KEY")
    issuer = os.environ.get("JWT_LOCAL_ISSUER", "enterprise-ai-ops-local")
    audience = os.environ.get("JWT_LOCAL_AUDIENCE", "enterprise-ai-ops-api")
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY is required")
    now = int(time.time())
    return jwt.encode(
        {
            "iss": issuer,
            "sub": subject,
            "aud": audience,
            "iat": now,
            "exp": now + 3600,
        },
        secret,
        algorithm="HS256",
    )


if __name__ == "__main__":
    command = os.environ.get("COMMAND", "seed")
    if command == "token":
        print(_token(os.environ.get("SEED_DEMO_SUBJECT", "demo-operator")))
    elif command == "approver-token":
        print(_token(os.environ.get("SEED_DEMO_APPROVER_SUBJECT", "demo-approver")))
    else:
        print(json.dumps(asyncio.run(_bootstrap()), indent=2))
