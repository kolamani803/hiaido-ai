from enterprise_ai_ops_security.identity import Principal, Role, TenantMembership
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class PostgresMembershipRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def resolve_principal(self, issuer: str, subject: str) -> Principal:
        result = await self._session.execute(
            text(
                """
                SELECT issuer, subject, tenant_id, roles
                FROM app_resolve_principal(:issuer, :subject)
                """
            ),
            {"issuer": issuer, "subject": subject},
        )
        rows = result.mappings().all()
        if not rows:
            raise LookupError("principal is not registered")

        memberships: dict[str, TenantMembership] = {}
        for row in rows:
            tenant_id = row["tenant_id"]
            if tenant_id is None:
                continue
            normalized_tenant_id = str(tenant_id)
            roles = frozenset(Role(role) for role in row["roles"])
            memberships[normalized_tenant_id] = TenantMembership(normalized_tenant_id, roles)

        first = rows[0]
        return Principal(
            issuer=str(first["issuer"]),
            subject=str(first["subject"]),
            memberships=memberships,
        )
