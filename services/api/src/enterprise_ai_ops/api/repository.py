from collections.abc import Mapping
from typing import Protocol

from enterprise_ai_ops_security.identity import Principal, TenantMembership


class MembershipRepository(Protocol):
    async def resolve_principal(self, issuer: str, subject: str) -> Principal: ...


class InMemoryMembershipRepository:
    """Unit-test-only repository. Production applications require Postgres."""

    def __init__(self, principals: Mapping[tuple[str, str], Principal]) -> None:
        self._principals = dict(principals)

    async def resolve_principal(self, issuer: str, subject: str) -> Principal:
        return self._principals[(issuer, subject)]

    @classmethod
    def from_memberships(
        cls,
        *,
        issuer: str,
        subject: str,
        memberships: tuple[TenantMembership, ...],
    ) -> "InMemoryMembershipRepository":
        principal = Principal(
            issuer=issuer,
            subject=subject,
            memberships={membership.tenant_id: membership for membership in memberships},
        )
        return cls({(issuer, subject): principal})
