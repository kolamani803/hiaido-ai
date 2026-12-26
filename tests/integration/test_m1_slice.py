import os
import time
import unittest
from datetime import UTC, datetime
from secrets import token_hex
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx
import jwt
import pytest
from enterprise_ai_ops.agents.contracts import AgentBuildRequest, AgentExecuteRequest
from enterprise_ai_ops.agents.execution import SyntheticReadCapabilityExecutor
from enterprise_ai_ops.agents.repository import PostgresAgentRepository
from enterprise_ai_ops.agents.service import AgentPolicyError, AgentService
from enterprise_ai_ops.api.config import Environment, Settings
from enterprise_ai_ops.api.main import create_app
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
)
from enterprise_ai_ops.connectors.repository import PostgresConnectorRepository
from enterprise_ai_ops.connectors.service import ConnectorService
from enterprise_ai_ops.dashboards.contracts import DashboardGenerateRequest
from enterprise_ai_ops.dashboards.repository import PostgresDashboardRepository
from enterprise_ai_ops.dashboards.service import DashboardService
from enterprise_ai_ops.graph.adapters import SyntheticGraphAdapter
from enterprise_ai_ops.graph.contracts import (
    NormalizedGraphDiscovery,
    NormalizedGraphResource,
    RelationStatus,
    ResourceClass,
)
from enterprise_ai_ops.graph.repository import PostgresGraphRepository
from enterprise_ai_ops.graph.service import GraphService
from enterprise_ai_ops_security.tenant_context import TenantContextProof
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
DEMO_TENANT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:demo-organization")
TEST_TENANT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:test-customer")
CONTEXT_KEY = os.environ.get(
    "TENANT_CONTEXT_KEY",
    "replace-with-a-long-random-local-development-only-key",
)


async def _set_tenant_context(session: AsyncSession, tenant_id: UUID) -> None:
    proof = TenantContextProof.create(str(tenant_id), CONTEXT_KEY)
    await session.execute(
        text("SELECT set_config('app.tenant_context', :proof, true)"),
        {"proof": proof.serialize()},
    )


@pytest.mark.integration
@unittest.skipUnless(TEST_DATABASE_URL, "TEST_DATABASE_URL is required")
class M1PostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        if TEST_DATABASE_URL is None:
            self.skipTest("TEST_DATABASE_URL is required")
        self.engine = create_async_engine(TEST_DATABASE_URL)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.connector_ids: list[UUID] = []
        self.agent_ids: list[UUID] = []
        self.dashboard_ids: list[UUID] = []

    async def asyncTearDown(self) -> None:
        async with self.sessions() as session:
            async with session.begin():
                await _set_tenant_context(session, DEMO_TENANT)
                if self.dashboard_ids:
                    await session.execute(
                        text("DELETE FROM dashboard WHERE id = ANY(:ids)"),
                        {"ids": self.dashboard_ids},
                    )
                if self.agent_ids:
                    await session.execute(
                        text("DELETE FROM agent WHERE id = ANY(:ids)"),
                        {"ids": self.agent_ids},
                    )
                if self.connector_ids:
                    await session.execute(
                        text("DELETE FROM connector WHERE id = ANY(:ids)"),
                        {"ids": self.connector_ids},
                    )
        await self.engine.dispose()

    async def _create_connector(self) -> UUID:
        async with self.sessions() as session:
            async with session.begin():
                await _set_tenant_context(session, DEMO_TENANT)
                repository = PostgresConnectorRepository(session, str(DEMO_TENANT))
                adapters = {
                    "synthetic": MCPCompatibleInProcessAdapter(
                        SyntheticInProcessServer(),
                        simulation_only=True,
                    )
                }
                service = ConnectorService(repository, adapters)
                connector = await service.create(
                    ConnectorCreate(
                        name=f"m1-{uuid4()}",
                        environment="integration",
                        simulation=True,
                        transport=ConnectorTransport.IN_PROCESS,
                        adapter_key="synthetic",
                    )
                )
                self.connector_ids.append(connector.id)
                await service.discover(connector.id)
                for target in await service.targets(connector.id):
                    await service.onboard_target(
                        connector.id,
                        target.id,
                        TargetOnboardingRequest(
                            approved=True,
                            credential_ref=(
                                f"secret-manager://simulation/integration/{target.target_key}"
                            ),
                        ),
                        "integration:approver",
                    )
        return connector.id

    async def test_graph_traversal_collision_provenance_and_tenant_isolation(self) -> None:
        connector_id = await self._create_connector()
        async with self.sessions() as session:
            async with session.begin():
                await _set_tenant_context(session, DEMO_TENANT)
                connector_repository = PostgresConnectorRepository(session, str(DEMO_TENANT))
                graph_repository = PostgresGraphRepository(session, str(DEMO_TENANT))
                graph_service = GraphService(
                    graph_repository,
                    connector_repository,
                    {"synthetic": SyntheticGraphAdapter()},
                )
                ingested = await graph_service.ingest(connector_id)
                resources = await graph_service.resources(connector_id, None)
                commerce = next(
                    resource
                    for resource in resources
                    if resource.resource_key == "service:commerce"
                )
                traversal = await graph_service.neighbors(
                    commerce.id,
                    depth=3,
                    minimum_confidence=0.7,
                    statuses={RelationStatus.CONFIRMED, RelationStatus.INFERRED},
                )

                self.assertEqual(ingested.resources_ingested, 5)
                self.assertTrue(all(resource.evidence for resource in resources))
                self.assertTrue(all(resource.provenance["simulation"] for resource in resources))
                self.assertIn(
                    "target:compute-a",
                    {neighbor.resource.resource_key for neighbor in traversal.neighbors},
                )
                self.assertTrue(
                    all(neighbor.relationship.evidence for neighbor in traversal.neighbors)
                )
                self.assertLessEqual(
                    max(neighbor.depth for neighbor in traversal.neighbors),
                    3,
                )

                connector = await connector_repository.get_connector(connector_id)
                self.assertIsNotNone(connector)
                if connector is None:
                    self.fail("connector unexpectedly missing")
                observed = datetime.now(UTC).replace(microsecond=0)
                collision = [
                    NormalizedGraphResource(
                        resource_key="shared-key",
                        target_key=target_key,
                        display_name="Same display name",
                        resource_class=ResourceClass.STORAGE,
                        attributes={},
                        provenance={"simulation": True, "source": target_key},
                        source_record={"id": "same-name"},
                        evidence_reference=f"record://{target_key}/same-name",
                        observed_at=observed,
                        confidence=1.0,
                    )
                    for target_key in ("target-primary", "target-analytics")
                ]
                await graph_repository.ingest(
                    connector,
                    NormalizedGraphDiscovery(resources=collision, relationships=[]),
                )
                duplicate_name = [
                    resource
                    for resource in await graph_service.resources(connector_id, None)
                    if resource.display_name == "Same display name"
                ]
                self.assertEqual(len(duplicate_name), 2)
                self.assertEqual(len({resource.target_id for resource in duplicate_name}), 2)

        async with self.sessions() as other:
            async with other.begin():
                await _set_tenant_context(other, TEST_TENANT)
                hidden = PostgresGraphRepository(other, str(TEST_TENANT))
                self.assertEqual(await hidden.list_resources(connector_id, None), [])
                self.assertEqual(
                    await hidden.neighbors(
                        commerce.id,
                        max_depth=3,
                        minimum_confidence=0,
                        statuses={RelationStatus.CONFIRMED},
                    ),
                    [],
                )

    async def test_governed_agent_and_dashboard_revalidate_current_manifests(self) -> None:
        connector_id = await self._create_connector()
        async with self.sessions() as session:
            async with session.begin():
                await _set_tenant_context(session, DEMO_TENANT)
                connector_repository = PostgresConnectorRepository(session, str(DEMO_TENANT))
                connector_service = ConnectorService(
                    connector_repository,
                    {
                        "synthetic": MCPCompatibleInProcessAdapter(
                            SyntheticInProcessServer(), simulation_only=True
                        )
                    },
                )
                capabilities = await connector_service.capabilities(connector_id)
                reads = [
                    capability
                    for capability in capabilities
                    if capability.operation is Operation.READ
                ]
                for capability in reads:
                    await connector_service.review(
                        capability.id,
                        ReviewRequest(approved=True),
                        "integration:approver",
                    )

                agent_repository = PostgresAgentRepository(session, str(DEMO_TENANT))
                agent_service = AgentService(
                    agent_repository,
                    SyntheticReadCapabilityExecutor(),
                )
                agent = await agent_service.build(
                    AgentBuildRequest(
                        name=f"read-agent-{uuid4()}",
                        capability_ids=[capability.id for capability in reads],
                    ),
                    "integration:operator",
                    tenant_id=str(DEMO_TENANT),
                )
                self.agent_ids.append(agent.id)
                execution = await agent_service.execute(
                    agent.id,
                    AgentExecuteRequest(),
                    tenant_id=str(DEMO_TENANT),
                )

                dashboard_repository = PostgresDashboardRepository(session, str(DEMO_TENANT))
                dashboard = await DashboardService(dashboard_repository).generate(
                    DashboardGenerateRequest(
                        name=f"operations-{uuid4()}",
                        capability_ids=[capability.id for capability in reads],
                    ),
                    tenant_id=str(DEMO_TENANT),
                    generated_by="integration:operator",
                )
                self.dashboard_ids.append(dashboard.id)
                persisted_agents = await agent_repository.list()
                persisted_dashboards = await dashboard_repository.list()

                self.assertTrue(agent.active)
                self.assertTrue(agent.definition.read_only)
                self.assertEqual(execution.evidence.operation, Operation.READ)
                self.assertFalse(execution.evidence.provenance["model_call"])
                self.assertEqual(
                    {panel.type.value for panel in dashboard.definition.panels},
                    {"kpi", "timeline", "table"},
                )
                self.assertTrue(
                    all(
                        panel.binding.tenant_id == DEMO_TENANT
                        for panel in dashboard.definition.panels
                    )
                )
                self.assertEqual(
                    [item.id for item in persisted_agents if item.id == agent.id],
                    [agent.id],
                )
                self.assertEqual(
                    [item.id for item in persisted_dashboards if item.id == dashboard.id],
                    [dashboard.id],
                )

        async with self.sessions() as other:
            async with other.begin():
                await _set_tenant_context(other, TEST_TENANT)
                other_agents = AgentService(
                    PostgresAgentRepository(other, str(TEST_TENANT)),
                    SyntheticReadCapabilityExecutor(),
                )
                with self.assertRaises(AgentPolicyError):
                    await other_agents.build(
                        AgentBuildRequest(
                            name="cross-tenant",
                            capability_ids=[reads[0].id],
                        ),
                        "integration:operator",
                        tenant_id=str(TEST_TENANT),
                    )

    async def test_all_m1_tables_enforce_signed_rls_and_routes_audit_builds(self) -> None:
        secret = token_hex(32)
        settings = Settings(
            environment=Environment.TEST,
            database_url=TEST_DATABASE_URL,
            jwt_secret_key=secret,
            jwt_local_issuer="enterprise-ai-ops-local",
            jwt_local_audience="enterprise-ai-ops-api",
            tenant_context_key=CONTEXT_KEY,
        )
        token = jwt.encode(
            {
                "iss": "enterprise-ai-ops-local",
                "sub": "demo-operator",
                "aud": "enterprise-ai-ops-api",
                "exp": int(time.time()) + 300,
            },
            secret,
            algorithm="HS256",
        )
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": str(DEMO_TENANT),
        }
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                connector = await client.post(
                    "/api/v1/connectors",
                    headers=headers,
                    json={
                        "name": f"routes-{uuid4()}",
                        "environment": "integration",
                        "simulation": True,
                        "transport": "in_process",
                        "adapter_key": "synthetic",
                    },
                )
                self.assertEqual(connector.status_code, 201, connector.text)
                connector_id = UUID(connector.json()["id"])
                self.connector_ids.append(connector_id)
                discovered = await client.post(
                    f"/api/v1/connectors/{connector_id}/discoveries",
                    headers=headers,
                )
                self.assertEqual(discovered.status_code, 201, discovered.text)
                targets = (
                    await client.get(
                        f"/api/v1/connectors/{connector_id}/targets",
                        headers=headers,
                    )
                ).json()
                for target in targets:
                    onboarded = await client.post(
                        (f"/api/v1/connectors/{connector_id}/targets/{target['id']}/onboarding"),
                        headers=headers,
                        json={
                            "approved": True,
                            "credential_ref": (
                                f"secret-manager://simulation/routes/{target['target_key']}"
                            ),
                        },
                    )
                    self.assertEqual(onboarded.status_code, 200, onboarded.text)
                capabilities_response = await client.get(
                    f"/api/v1/capabilities?connector_id={connector_id}",
                    headers=headers,
                )
                capabilities = capabilities_response.json()
                reads = [
                    capability for capability in capabilities if capability["operation"] == "read"
                ]
                for capability in reads:
                    reviewed = await client.post(
                        f"/api/v1/capabilities/{capability['id']}/review",
                        headers=headers,
                        json={"approved": True},
                    )
                    self.assertEqual(reviewed.status_code, 200, reviewed.text)

                graph = await client.post(
                    "/api/v1/graph/ingest",
                    headers=headers,
                    json={"connector_id": str(connector_id)},
                )
                self.assertEqual(graph.status_code, 201, graph.text)
                resources = await client.get(
                    f"/api/v1/graph/resources?connector_id={connector_id}",
                    headers=headers,
                )
                self.assertEqual(resources.status_code, 200, resources.text)
                source = next(
                    resource
                    for resource in resources.json()
                    if resource["resource_key"] == "service:commerce"
                )
                neighbors = await client.get(
                    f"/api/v1/graph/resources/{source['id']}/neighbors?depth=2",
                    headers=headers,
                )
                self.assertEqual(neighbors.status_code, 200, neighbors.text)

                agent = await client.post(
                    "/api/v1/agents/build",
                    headers=headers,
                    json={
                        "name": f"routes-agent-{uuid4()}",
                        "capability_ids": [item["id"] for item in reads],
                    },
                )
                self.assertEqual(agent.status_code, 201, agent.text)
                self.agent_ids.append(UUID(agent.json()["id"]))
                dashboard = await client.post(
                    "/api/v1/dashboards/generate",
                    headers=headers,
                    json={
                        "name": f"routes-dashboard-{uuid4()}",
                        "capability_ids": [item["id"] for item in reads],
                    },
                )
                self.assertEqual(dashboard.status_code, 201, dashboard.text)
                self.dashboard_ids.append(UUID(dashboard.json()["id"]))
                self.assertTrue(
                    all(
                        panel["binding"]["tenant_id"] == str(DEMO_TENANT)
                        for panel in dashboard.json()["schema"]["panels"]
                    )
                )

        async with self.sessions() as session:
            async with session.begin():
                await _set_tenant_context(session, DEMO_TENANT)
                flags = (
                    await session.execute(
                        text(
                            """
                            SELECT relname, relrowsecurity, relforcerowsecurity
                            FROM pg_class
                            WHERE relname = ANY(
                                ARRAY[
                                    'graph_resource', 'graph_relationship', 'graph_evidence',
                                    'agent', 'agent_definition', 'agent_capability',
                                    'dashboard', 'dashboard_version'
                                ]::name[]
                            )
                            """
                        )
                    )
                ).mappings()
                rows = flags.all()
                self.assertEqual(len(rows), 8)
                self.assertTrue(all(row["relrowsecurity"] for row in rows))
                self.assertTrue(all(row["relforcerowsecurity"] for row in rows))
                actions = (
                    await session.scalars(
                        text(
                            """
                            SELECT action FROM audit_event
                            WHERE tenant_id = :tenant_id
                              AND resource_id IN (:connector_id, :agent_id, :dashboard_id)
                            ORDER BY sequence
                            """
                        ),
                        {
                            "tenant_id": DEMO_TENANT,
                            "connector_id": str(connector_id),
                            "agent_id": str(self.agent_ids[-1]),
                            "dashboard_id": str(self.dashboard_ids[-1]),
                        },
                    )
                ).all()
                self.assertIn("graph.ingest", actions)
                self.assertIn("agent.build", actions)
                self.assertIn("dashboard.generate", actions)


if __name__ == "__main__":
    unittest.main()
