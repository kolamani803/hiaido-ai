import asyncio
import os
from uuid import NAMESPACE_URL as UUID_NAMESPACE
from uuid import UUID, uuid5

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

LOCAL_ISSUER = "enterprise-ai-ops-local"
DEMO_NAME = "Demo Organization (simulation)"
TEST_CUSTOMER_NAME = "Test Customer"


async def _upsert_tenant(connection: AsyncConnection, name: str, identifier: UUID) -> UUID:
    result = await connection.execute(
        text(
            """
            INSERT INTO tenant (id, name, simulation)
            VALUES (:id, :name, :simulation)
            ON CONFLICT (name) DO UPDATE SET simulation = EXCLUDED.simulation
            RETURNING id
            """
        ),
        {
            "id": identifier,
            "name": name,
            "simulation": name == DEMO_NAME,
        },
    )
    return UUID(str(result.scalar_one()))


async def _upsert_actor(
    connection: AsyncConnection, issuer: str, subject: str, identifier: UUID
) -> UUID:
    result = await connection.execute(
        text(
            """
            INSERT INTO actor (id, issuer, subject)
            VALUES (:id, :issuer, :subject)
            ON CONFLICT (issuer, subject) DO UPDATE SET issuer = EXCLUDED.issuer
            RETURNING id
            """
        ),
        {"id": identifier, "issuer": issuer, "subject": subject},
    )
    return UUID(str(result.scalar_one()))


async def _grant_membership(
    connection: AsyncConnection,
    tenant_id: UUID,
    actor_id: UUID,
    identifier: UUID,
    *,
    roles: list[str] | None = None,
) -> None:
    await connection.execute(
        text(
            """
            INSERT INTO tenant_membership (id, tenant_id, actor_id, roles)
            VALUES (:id, :tenant_id, :actor_id, CAST(:roles AS varchar[]))
            ON CONFLICT (tenant_id, actor_id)
            DO UPDATE SET roles = EXCLUDED.roles
            """
        ),
        {
            "id": identifier,
            "tenant_id": tenant_id,
            "actor_id": actor_id,
            "roles": roles or ["tenant_admin"],
        },
    )


async def _seed() -> tuple[UUID, UUID]:
    migration_url = os.environ.get("MIGRATION_DATABASE_URL")
    if not migration_url:
        raise RuntimeError("MIGRATION_DATABASE_URL is required")
    issuer = os.environ.get("SEED_ISSUER", os.environ.get("JWT_LOCAL_ISSUER", LOCAL_ISSUER))
    demo_subject = os.environ.get("SEED_DEMO_SUBJECT", "demo-operator")
    approver_subject = os.environ.get("SEED_DEMO_APPROVER_SUBJECT", "demo-approver")
    test_subject = os.environ.get("SEED_TEST_SUBJECT", "test-operator")

    demo_tenant_id = uuid5(UUID_NAMESPACE, "enterprise-ai-ops:demo-organization")
    test_tenant_id = uuid5(UUID_NAMESPACE, "enterprise-ai-ops:test-customer")
    demo_actor_id = uuid5(UUID_NAMESPACE, f"enterprise-ai-ops:actor:{issuer}:{demo_subject}")
    approver_actor_id = uuid5(
        UUID_NAMESPACE, f"enterprise-ai-ops:actor:{issuer}:{approver_subject}"
    )
    test_actor_id = uuid5(UUID_NAMESPACE, f"enterprise-ai-ops:actor:{issuer}:{test_subject}")

    engine = create_async_engine(migration_url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            demo_tenant = await _upsert_tenant(connection, DEMO_NAME, demo_tenant_id)
            test_tenant = await _upsert_tenant(connection, TEST_CUSTOMER_NAME, test_tenant_id)
            demo_actor = await _upsert_actor(connection, issuer, demo_subject, demo_actor_id)
            approver_actor = await _upsert_actor(
                connection, issuer, approver_subject, approver_actor_id
            )
            test_actor = await _upsert_actor(connection, issuer, test_subject, test_actor_id)
            await _grant_membership(
                connection,
                demo_tenant,
                demo_actor,
                uuid5(UUID_NAMESPACE, f"enterprise-ai-ops:membership:{demo_tenant}:{demo_actor}"),
            )
            await _grant_membership(
                connection,
                demo_tenant,
                approver_actor,
                uuid5(
                    UUID_NAMESPACE,
                    f"enterprise-ai-ops:membership:{demo_tenant}:{approver_actor}",
                ),
                roles=["approver"],
            )
            await _grant_membership(
                connection,
                test_tenant,
                test_actor,
                uuid5(UUID_NAMESPACE, f"enterprise-ai-ops:membership:{test_tenant}:{test_actor}"),
            )
            await connection.execute(
                text(
                    """
                    INSERT INTO project (id, tenant_id, name, description)
                    VALUES (:id, :tenant_id, 'Simulation project', 'Isolated local simulation')
                    ON CONFLICT (tenant_id, name) DO NOTHING
                    """
                ),
                {
                    "id": uuid5(
                        UUID_NAMESPACE, "enterprise-ai-ops:project:demo-simulation-project"
                    ),
                    "tenant_id": demo_tenant,
                },
            )
            await connection.execute(
                text(
                    """
                    INSERT INTO project (id, tenant_id, name, description)
                    VALUES (:id, :tenant_id, 'Customer project', 'Isolated local test data')
                    ON CONFLICT (tenant_id, name) DO NOTHING
                    """
                ),
                {
                    "id": uuid5(UUID_NAMESPACE, "enterprise-ai-ops:project:test-customer-project"),
                    "tenant_id": test_tenant,
                },
            )
    finally:
        await engine.dispose()
    return demo_tenant, test_tenant


def seed_demo() -> str:
    demo_tenant, test_tenant = asyncio.run(_seed())
    return f"{demo_tenant}:{test_tenant}"


if __name__ == "__main__":
    print(f"Seeded tenants: {seed_demo()}")
