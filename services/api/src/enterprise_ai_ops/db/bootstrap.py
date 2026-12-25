import asyncio
import os
import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


async def _bootstrap() -> None:
    migration_url = os.environ.get("MIGRATION_DATABASE_URL")
    app_role = os.environ.get("APP_DATABASE_ROLE")
    app_password = os.environ.get("APP_DATABASE_PASSWORD")
    context_key = os.environ.get("TENANT_CONTEXT_KEY")
    if not migration_url or not app_role or not app_password or not context_key:
        raise RuntimeError(
            "MIGRATION_DATABASE_URL, APP_DATABASE_ROLE, APP_DATABASE_PASSWORD, "
            "and TENANT_CONTEXT_KEY are required"
        )
    if re.fullmatch(r"[a-z][a-z0-9_]{0,62}", app_role) is None:
        raise RuntimeError("APP_DATABASE_ROLE must be a lower-case PostgreSQL identifier")
    quoted_role = f'"{app_role}"'
    quoted_password = "'" + app_password.replace("'", "''") + "'"
    engine = create_async_engine(migration_url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            exists = await connection.scalar(
                text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :role_name)"),
                {"role_name": app_role},
            )
            if not exists:
                await connection.exec_driver_sql(
                    f"CREATE ROLE {quoted_role} LOGIN NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
                )
            await connection.exec_driver_sql(
                f"ALTER ROLE {quoted_role} LOGIN NOSUPERUSER NOCREATEDB "
                "NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD " + quoted_password
            )
            await connection.exec_driver_sql(f"GRANT enterprise_ai_ops_runtime TO {quoted_role}")
            await connection.execute(
                text(
                    """
                    INSERT INTO app_context_secret (id, hmac_key)
                    VALUES (1, :context_key)
                    ON CONFLICT (id) DO UPDATE SET hmac_key = EXCLUDED.hmac_key
                    """
                ),
                {"context_key": context_key.encode("utf-8")},
            )
    finally:
        await engine.dispose()


def bootstrap_database() -> None:
    asyncio.run(_bootstrap())


if __name__ == "__main__":
    bootstrap_database()
    print("Database runtime role and tenant-context verifier configured.")
