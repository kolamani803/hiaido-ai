from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType


class Role(StrEnum):
    TENANT_ADMIN = "tenant_admin"
    OPERATOR = "operator"
    APPROVER = "approver"
    VIEWER = "viewer"


@dataclass(frozen=True, slots=True)
class TenantMembership:
    tenant_id: str
    roles: frozenset[Role]

    def permits(self, role: Role) -> bool:
        return role in self.roles or Role.TENANT_ADMIN in self.roles


@dataclass(frozen=True, slots=True)
class Principal:
    subject: str
    issuer: str
    memberships: Mapping[str, TenantMembership]

    def __post_init__(self) -> None:
        if not self.subject.strip() or not self.issuer.strip():
            raise ValueError("subject and issuer must be non-empty")
        object.__setattr__(self, "memberships", MappingProxyType(dict(self.memberships)))

    def require_tenant(self, tenant_id: str) -> TenantMembership:
        membership = self.memberships.get(tenant_id)
        if membership is None:
            raise PermissionError("tenant membership is required")
        return membership


@dataclass(frozen=True, slots=True)
class RequestIdentity:
    principal: Principal
    tenant: TenantMembership

    @property
    def tenant_id(self) -> str:
        return self.tenant.tenant_id

    def require_role(self, role: Role) -> None:
        if not self.tenant.permits(role):
            raise PermissionError(f"role {role.value} is required")
