import os
import time
import unittest
from collections.abc import Mapping
from secrets import token_hex
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx
import jwt
import pytest
from enterprise_ai_ops.api.config import Environment, Settings
from enterprise_ai_ops.api.main import create_app
from enterprise_ai_ops.connectors.adapters import (
    ConnectorAdapter,
    MCPCompatibleInProcessAdapter,
    SyntheticInProcessServer,
)
from enterprise_ai_ops.connectors.contracts import (
    ConnectorCreate,
    ConnectorTransport,
    MCPTool,
    Operation,
    ReviewRequest,
    VerificationStatus,
)
from enterprise_ai_ops.connectors.repository import PostgresConnectorRepository
from enterprise_ai_ops.connectors.service import ConnectorNotFoundError, ConnectorService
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


async def _set_tenant_context(session: AsyncSession, tenant_id: str) -> None:
    proof = TenantContextProof.create(tenant_id, CONTEXT_KEY)
    await session.execute(
        text("SELECT set_config('app.tenant_context', :proof, true)"),
        {"proof": proof.serialize()},
    )


class MutableSyntheticServer(SyntheticInProcessServer):
    def __init__(self) -> None:
        self.drifted = False

    async def list_tools(self) -> list[MCPTool]:
        tools = await super().list_tools()
        if not self.drifted:
            return tools
        changed = tools[0].model_copy(
            deep=True,
            update={"description": "Retrieve one operational record after schema evolution."},
        )
        return [changed, *tools[1:]]


@pytest.mark.integration
@unittest.skipUnless(TEST_DATABASE_URL, "TEST_DATABASE_URL is required")
class ConnectorPostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        if TEST_DATABASE_URL is None:
            self.skipTest("TEST_DATABASE_URL is required")
        self.engine = create_async_engine(TEST_DATABASE_URL)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.created_connectors: list[object] = []

    async def asyncTearDown(self) -> None:
        async with self.sessions() as session:
            async with session.begin():
                await _set_tenant_context(session, str(DEMO_TENANT))
                if self.created_connectors:
                    await session.execute(
                        text("DELETE FROM connector WHERE id = ANY(:ids)"),
                        {"ids": self.created_connectors},
                    )
        await self.engine.dispose()

    async def test_discovery_persists_targets_drift_and_safe_defaults(self) -> None:
        server = MutableSyntheticServer()
        adapters: Mapping[str, ConnectorAdapter] = {
            "synthetic": MCPCompatibleInProcessAdapter(server, simulation_only=True)
        }
        name = f"integration-connector-{uuid4()}"
        async with self.sessions() as session:
            async with session.begin():
                await _set_tenant_context(session, str(DEMO_TENANT))
                repository = PostgresConnectorRepository(session, str(DEMO_TENANT))
                service = ConnectorService(repository, adapters)
                connector = await service.create(
                    ConnectorCreate(
                        name=name,
                        environment="integration",
                        simulation=True,
                        transport=ConnectorTransport.IN_PROCESS,
                        adapter_key="synthetic",
                        credential_ref="secret-manager://integration/synthetic",
                    )
                )
                self.created_connectors.append(connector.id)
                first = await service.discover(connector.id)
                unchanged = await service.discover(connector.id)
                server.drifted = True
                drifted = await service.discover(connector.id)

                targets = await service.targets(connector.id)
                capabilities = await service.capabilities(connector.id)

                self.assertEqual(first.manifest_version, 1)
                self.assertEqual(unchanged.manifest_version, 1)
                self.assertEqual(unchanged.manifest_id, first.manifest_id)
                self.assertEqual(drifted.manifest_version, 2)
                self.assertNotEqual(drifted.manifest_id, first.manifest_id)
                self.assertEqual(len(targets), 5)
                self.assertIn(
                    {
                        "target_type": "synthetic_store",
                        "target_id": "target-primary",
                        "partition": "primary",
                    },
                    [target.selector_metadata for target in targets],
                )
                self.assertTrue(capabilities)
                self.assertTrue(all(not capability.enabled for capability in capabilities))
                self.assertTrue(
                    all(
                        capability.verification_status.value == "pending"
                        for capability in capabilities
                    )
                )

                write = next(
                    capability
                    for capability in capabilities
                    if capability.operation is Operation.WRITE
                )
                reviewed_write = await service.review(
                    write.id,
                    ReviewRequest(approved=True),
                    "integration:operator",
                )
                self.assertEqual(
                    reviewed_write.verification_status,
                    VerificationStatus.APPROVED,
                )
                self.assertFalse(reviewed_write.enabled)

                read = next(
                    capability
                    for capability in capabilities
                    if capability.operation is Operation.READ
                )
                reviewed_read = await service.review(
                    read.id,
                    ReviewRequest(
                        approved=True,
                        semantic_class="record.approved",
                        domain="approved-records",
                    ),
                    "integration:approver",
                )
                self.assertTrue(reviewed_read.enabled)
                self.assertEqual(reviewed_read.semantic_class, "record.approved")

    async def test_connector_data_is_hidden_from_other_signed_tenant(self) -> None:
        adapter: Mapping[str, ConnectorAdapter] = {
            "synthetic": MCPCompatibleInProcessAdapter(
                SyntheticInProcessServer(),
                simulation_only=True,
            )
        }
        async with self.sessions() as session:
            async with session.begin():
                await _set_tenant_context(session, str(DEMO_TENANT))
                service = ConnectorService(
                    PostgresConnectorRepository(session, str(DEMO_TENANT)),
                    adapter,
                )
                connector = await service.create(
                    ConnectorCreate(
                        name=f"isolation-{uuid4()}",
                        environment="integration",
                        simulation=True,
                        transport=ConnectorTransport.IN_PROCESS,
                        adapter_key="synthetic",
                    )
                )
                self.created_connectors.append(connector.id)
                await service.discover(connector.id)

        async with self.sessions() as session:
            async with session.begin():
                await _set_tenant_context(session, str(TEST_TENANT))
                repository = PostgresConnectorRepository(session, str(TEST_TENANT))
                self.assertIsNone(await repository.get_connector(connector.id))
                self.assertEqual(await repository.list_targets(connector.id), [])
                self.assertEqual(await repository.list_capabilities(connector.id), [])
                with self.assertRaises(ConnectorNotFoundError):
                    await ConnectorService(repository, adapter).targets(connector.id)

    async def test_all_connector_tables_force_signed_tenant_context_rls(self) -> None:
        async with self.sessions() as session:
            async with session.begin():
                result = await session.execute(
                    text(
                        """
                        SELECT relname, relrowsecurity, relforcerowsecurity
                        FROM pg_class
                        WHERE relname IN (
                            'connector',
                            'execution_target',
                            'discovery_run',
                            'capability_manifest',
                            'capability'
                        )
                        """
                    )
                )
                flags = result.mappings().all()
                self.assertEqual(len(flags), 5)
                self.assertTrue(all(row["relrowsecurity"] for row in flags))
                self.assertTrue(all(row["relforcerowsecurity"] for row in flags))

    async def test_api_routes_use_the_authorized_request_transaction(self) -> None:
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
        app = create_app(settings)
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": str(DEMO_TENANT),
        }
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://test",
            ) as client:
                created = await client.post(
                    "/api/v1/connectors",
                    headers=headers,
                    json={
                        "name": f"route-{uuid4()}",
                        "environment": "integration-route",
                        "simulation": True,
                        "transport": "in_process",
                        "adapter_key": "synthetic",
                    },
                )
                self.assertEqual(created.status_code, 201, created.text)
                connector_id = UUID(created.json()["id"])
                self.created_connectors.append(connector_id)

                discovered = await client.post(
                    f"/api/v1/connectors/{connector_id}/discoveries",
                    headers=headers,
                )
                self.assertEqual(discovered.status_code, 201, discovered.text)
                self.assertEqual(discovered.json()["manifest_version"], 1)

                targets = await client.get(
                    f"/api/v1/connectors/{connector_id}/targets",
                    headers=headers,
                )
                self.assertEqual(targets.status_code, 200, targets.text)
                self.assertEqual(len(targets.json()), 5)

                capabilities = await client.get(
                    f"/api/v1/capabilities?connector_id={connector_id}",
                    headers=headers,
                )
                self.assertEqual(capabilities.status_code, 200, capabilities.text)
                self.assertTrue(
                    all(not capability["enabled"] for capability in capabilities.json())
                )


if __name__ == "__main__":
    unittest.main()
