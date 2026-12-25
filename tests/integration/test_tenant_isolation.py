import os
import unittest
from uuid import NAMESPACE_URL, uuid4, uuid5

import asyncpg
import pytest
from enterprise_ai_ops.api.postgres_repository import PostgresMembershipRepository
from enterprise_ai_ops.audit import AuditWriter
from enterprise_ai_ops_security.tenant_context import TenantContextProof
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
DEMO_TENANT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:demo-organization")
TEST_TENANT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:test-customer")
DEMO_ACTOR = uuid5(
    NAMESPACE_URL,
    (
        "enterprise-ai-ops:actor:"
        f"{os.environ.get('SEED_ISSUER', 'enterprise-ai-ops-local')}:"
        f"{os.environ.get('SEED_DEMO_SUBJECT', 'demo-operator')}"
    ),
)
DEMO_PROJECT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:project:demo-simulation-project")
TEST_PROJECT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:project:test-customer-project")
CONTEXT_KEY = os.environ.get(
    "TENANT_CONTEXT_KEY",
    "replace-with-a-long-random-local-development-only-key",
)


def _asyncpg_url(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://", 1).replace(
        "postgresql+psycopg://", "postgresql://", 1
    )


@pytest.mark.integration
@unittest.skipUnless(TEST_DATABASE_URL, "TEST_DATABASE_URL is required")
class TenantIsolationTests(unittest.IsolatedAsyncioTestCase):
    connection: asyncpg.Connection

    async def asyncSetUp(self) -> None:
        if TEST_DATABASE_URL is None:
            self.skipTest("TEST_DATABASE_URL is required")
        self.connection = await asyncpg.connect(_asyncpg_url(TEST_DATABASE_URL))

    async def asyncTearDown(self) -> None:
        await self.connection.close()

    async def _set_tenant_context(
        self,
        connection: asyncpg.Connection,
        tenant_id: str,
    ) -> None:
        proof = TenantContextProof.create(tenant_id, CONTEXT_KEY)
        await connection.execute(
            "SELECT set_config('app.tenant_context', $1, true)",
            proof.serialize(),
        )

    async def test_repository_resolves_database_roles_without_token_claims(self) -> None:
        if TEST_DATABASE_URL is None:
            self.skipTest("TEST_DATABASE_URL is required")
        engine = create_async_engine(TEST_DATABASE_URL)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with session_factory() as session:
                principal = await PostgresMembershipRepository(session).resolve_principal(
                    os.environ.get("SEED_ISSUER", "enterprise-ai-ops-local"),
                    os.environ.get("SEED_DEMO_SUBJECT", "demo-operator"),
                )
        finally:
            await engine.dispose()

        self.assertEqual(principal.subject, os.environ.get("SEED_DEMO_SUBJECT", "demo-operator"))
        self.assertEqual(
            set(principal.require_tenant(str(DEMO_TENANT)).roles),
            {"tenant_admin"},
        )

    async def test_runtime_role_has_no_rls_bypass_and_direct_reads_are_isolated(self) -> None:
        role = await self.connection.fetchrow(
            """
            SELECT rolsuper, rolbypassrls
            FROM pg_roles
            WHERE rolname = current_user
            """
        )
        self.assertIsNotNone(role)
        if role is None:
            self.fail("runtime role is not visible")
        self.assertFalse(role["rolsuper"])
        self.assertFalse(role["rolbypassrls"])

        table_flags = await self.connection.fetchrow(
            """
            SELECT relrowsecurity, relforcerowsecurity
            FROM pg_class
            WHERE oid = 'project'::regclass
            """
        )
        self.assertIsNotNone(table_flags)
        if table_flags is None:
            self.fail("project relation is not visible")
        self.assertTrue(table_flags["relrowsecurity"])
        self.assertTrue(table_flags["relforcerowsecurity"])

        membership_flags = await self.connection.fetchrow(
            """
            SELECT relrowsecurity, relforcerowsecurity
            FROM pg_class
            WHERE oid = 'tenant_membership'::regclass
            """
        )
        if membership_flags is None:
            self.fail("tenant_membership relation is not visible")
        self.assertTrue(membership_flags["relrowsecurity"])
        self.assertTrue(membership_flags["relforcerowsecurity"])

        without_tenant = await self.connection.fetch("SELECT id FROM project")
        self.assertEqual(without_tenant, [])

        async with self.connection.transaction():
            await self._set_tenant_context(self.connection, str(DEMO_TENANT))
            visible = await self.connection.fetch("SELECT id, tenant_id FROM project")
            self.assertEqual({row["id"] for row in visible}, {DEMO_PROJECT})
            hidden = await self.connection.fetchval(
                "SELECT id FROM project WHERE id = $1", TEST_PROJECT
            )
            self.assertIsNone(hidden)

    async def test_actor_in_one_tenant_cannot_membership_spoof_another(self) -> None:
        with self.assertRaises(asyncpg.InsufficientPrivilegeError):
            async with self.connection.transaction():
                await self._set_tenant_context(self.connection, str(DEMO_TENANT))
                await self.connection.execute(
                    """
                    INSERT INTO tenant_membership (id, tenant_id, actor_id, roles)
                    VALUES ($1, $2, $3, ARRAY['tenant_admin']::varchar[])
                    """,
                    uuid4(),
                    TEST_TENANT,
                    DEMO_ACTOR,
                )

    async def test_runtime_role_cannot_forge_unsigned_tenant_context(self) -> None:
        async with self.connection.transaction():
            await self.connection.execute(
                "SELECT set_config('app.tenant_context', $1, true)",
                str(TEST_TENANT),
            )
            forged = await self.connection.fetch("SELECT id FROM project")
            self.assertEqual(forged, [])

    async def test_connection_context_resets_after_transaction(self) -> None:
        async with self.connection.transaction():
            await self._set_tenant_context(self.connection, str(DEMO_TENANT))
            self.assertEqual(
                await self.connection.fetchval("SELECT count(*) FROM project"),
                1,
            )

        self.assertEqual(
            await self.connection.fetchval("SELECT count(*) FROM project"),
            0,
        )

    async def test_audit_events_are_scoped_append_only_and_hash_chained(self) -> None:
        if TEST_DATABASE_URL is None:
            self.skipTest("TEST_DATABASE_URL is required")
        engine = create_async_engine(TEST_DATABASE_URL)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with session_factory() as session:
                async with session.begin():
                    proof = TenantContextProof.create(str(DEMO_TENANT), CONTEXT_KEY)
                    await session.execute(
                        text("SELECT set_config('app.tenant_context', :proof, true)"),
                        {"proof": proof.serialize()},
                    )
                    writer = AuditWriter(session)
                    first = await writer.append(
                        tenant_id=str(DEMO_TENANT),
                        actor_issuer="integration-test",
                        actor_subject="audit-test",
                        action="integration.test",
                        resource_type="test",
                        resource_id="audit-chain",
                        outcome="succeeded",
                        correlation_id=str(uuid4()),
                    )
                    second = await writer.append(
                        tenant_id=str(DEMO_TENANT),
                        actor_issuer="integration-test",
                        actor_subject="audit-test",
                        action="integration.test",
                        resource_type="test",
                        resource_id="audit-chain",
                        outcome="succeeded",
                        correlation_id=str(uuid4()),
                    )
                async with self.connection.transaction():
                    await self._set_tenant_context(self.connection, str(DEMO_TENANT))
                    stored = await self.connection.fetchval(
                        "SELECT previous_hash FROM audit_event WHERE id = $1", second.id
                    )
                    self.assertEqual(stored, first.event_hash)
                with self.assertRaises(asyncpg.InsufficientPrivilegeError):
                    async with self.connection.transaction():
                        await self._set_tenant_context(self.connection, str(DEMO_TENANT))
                        await self.connection.execute(
                            "UPDATE audit_event SET outcome = 'failed' WHERE id = $1",
                            second.id,
                        )
        finally:
            await engine.dispose()


if __name__ == "__main__":
    unittest.main()
