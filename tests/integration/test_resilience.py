import os
import time
import unittest
from secrets import token_hex
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx
import jwt
import pytest
from enterprise_ai_ops.api.config import Environment, Settings
from enterprise_ai_ops.api.main import create_app
from enterprise_ai_ops.resilience.repository import OutboxRepository
from enterprise_ai_ops_security.tenant_context import TenantContextProof
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
DEMO_TENANT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:demo-organization")
TEST_TENANT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:test-customer")
CONTEXT_KEY = os.environ.get(
    "TENANT_CONTEXT_KEY",
    "replace-with-a-long-random-local-development-only-key",
)


@pytest.mark.integration
@unittest.skipUnless(TEST_DATABASE_URL, "TEST_DATABASE_URL is required")
class ResiliencePostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        if TEST_DATABASE_URL is None:
            self.skipTest("TEST_DATABASE_URL is required")
        self.engine = create_async_engine(TEST_DATABASE_URL)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.secret = token_hex(32)
        self.settings = Settings(
            environment=Environment.TEST,
            database_url=TEST_DATABASE_URL,
            jwt_secret_key=self.secret,
            jwt_local_issuer="enterprise-ai-ops-local",
            jwt_local_audience="enterprise-ai-ops-api",
            tenant_context_key=CONTEXT_KEY,
        )

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    def _headers(self, subject: str, tenant: UUID = DEMO_TENANT) -> dict[str, str]:
        token = jwt.encode(
            {
                "iss": "enterprise-ai-ops-local",
                "sub": subject,
                "aud": "enterprise-ai-ops-api",
                "exp": int(time.time()) + 300,
            },
            self.secret,
            algorithm="HS256",
        )
        return {
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": str(tenant),
        }

    async def _seed_event(self, client: httpx.AsyncClient) -> None:
        response = await client.get(
            "/api/v1/auth/me",
            headers=self._headers("demo-operator"),
        )
        self.assertEqual(response.status_code, 200, response.text)

    async def test_outbox_is_atomic_bounded_and_tenant_scoped(self) -> None:
        app = create_app(self.settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                await self._seed_event(client)
                listed = await client.get(
                    "/api/v1/outbox",
                    headers=self._headers("demo-operator"),
                )
                self.assertEqual(listed.status_code, 200, listed.text)
                self.assertGreater(len(listed.json()), 0)
                pending_id = next(
                    item["id"] for item in listed.json() if item["status"] == "pending"
                )

                other = await client.get(
                    "/api/v1/outbox",
                    headers=self._headers("test-operator", TEST_TENANT),
                )
                self.assertEqual(other.status_code, 200, other.text)
                self.assertTrue(all(item["id"] != pending_id for item in other.json()))

                async with self.sessions() as session:
                    async with session.begin():
                        proof = TenantContextProof.create(str(DEMO_TENANT), CONTEXT_KEY)
                        await session.execute(
                            text("SELECT set_config('app.tenant_context', :proof, true)"),
                            {"proof": proof.serialize()},
                        )
                        await session.execute(
                            text(
                                """
                                UPDATE audit_outbox
                                SET available_at = CURRENT_TIMESTAMP + INTERVAL '1 day'
                                WHERE tenant_id = :tenant_id
                                """
                            ),
                            {"tenant_id": DEMO_TENANT},
                        )
                        await session.execute(
                            text(
                                """
                                UPDATE audit_outbox
                                SET max_attempts = 1, available_at = CURRENT_TIMESTAMP
                                WHERE tenant_id = :tenant_id AND id = :id
                                """
                            ),
                            {"tenant_id": DEMO_TENANT, "id": UUID(pending_id)},
                        )
                failed = await client.post(
                    "/api/v1/outbox/dispatch",
                    headers=self._headers("demo-operator"),
                    json={"limit": 1, "unexpected_failure_injection": True},
                )
                self.assertEqual(failed.status_code, 422, failed.text)
                async with self.sessions() as session:
                    async with session.begin():
                        proof = TenantContextProof.create(str(DEMO_TENANT), CONTEXT_KEY)
                        await session.execute(
                            text("SELECT set_config('app.tenant_context', :proof, true)"),
                            {"proof": proof.serialize()},
                        )
                        injected = await OutboxRepository(session, str(DEMO_TENANT)).dispatch(
                            limit=1,
                            injected_failure_ids={UUID(pending_id)},
                        )
                self.assertGreaterEqual(injected.dead_lettered, 1)
                refreshed = await client.get(
                    "/api/v1/outbox",
                    headers=self._headers("demo-operator"),
                )
                self.assertTrue(
                    any(
                        item["id"] == pending_id and item["status"] == "dead_letter"
                        for item in refreshed.json()
                    )
                )

    async def test_audit_and_outbox_share_the_same_rollback_boundary(self) -> None:
        from enterprise_ai_ops.audit import AuditWriter

        event_id = uuid4()
        try:
            async with self.sessions() as session:
                async with session.begin():
                    proof = TenantContextProof.create(str(DEMO_TENANT), CONTEXT_KEY)
                    await session.execute(
                        text("SELECT set_config('app.tenant_context', :proof, true)"),
                        {"proof": proof.serialize()},
                    )
                    await AuditWriter(session).append(
                        tenant_id=str(DEMO_TENANT),
                        actor_issuer="integration",
                        actor_subject="rollback",
                        action="resilience.rollback.test",
                        resource_type="test",
                        resource_id=str(event_id),
                        outcome="succeeded",
                        correlation_id=str(uuid4()),
                        metadata={},
                    )
                    raise RuntimeError("force transaction rollback")
        except RuntimeError:
            pass
        async with self.sessions() as session:
            async with session.begin():
                proof = TenantContextProof.create(str(DEMO_TENANT), CONTEXT_KEY)
                await session.execute(
                    text("SELECT set_config('app.tenant_context', :proof, true)"),
                    {"proof": proof.serialize()},
                )
                audit_count = await session.scalar(
                    text(
                        """
                        SELECT count(*) FROM audit_event
                        WHERE tenant_id = :tenant_id AND resource_id = :resource_id
                        """
                    ),
                    {"tenant_id": DEMO_TENANT, "resource_id": str(event_id)},
                )
                outbox_count = await session.scalar(
                    text(
                        """
                        SELECT count(*) FROM audit_outbox
                        WHERE tenant_id = :tenant_id AND aggregate_id = :aggregate_id
                        """
                    ),
                    {"tenant_id": DEMO_TENANT, "aggregate_id": str(event_id)},
                )
                self.assertEqual((audit_count, outbox_count), (0, 0))
