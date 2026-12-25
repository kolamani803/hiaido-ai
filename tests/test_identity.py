import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "security-common" / "src"))

from enterprise_ai_ops_security.identity import (  # noqa: E402
    Principal,
    Role,
    TenantMembership,
)


class IdentityTests(unittest.TestCase):
    def test_membership_is_required_for_selected_tenant(self) -> None:
        principal = Principal(
            subject="actor-1",
            issuer="local",
            memberships={"tenant-a": TenantMembership("tenant-a", frozenset({Role.VIEWER}))},
        )

        self.assertEqual(principal.require_tenant("tenant-a").tenant_id, "tenant-a")
        with self.assertRaises(PermissionError):
            principal.require_tenant("tenant-b")

    def test_tenant_admin_inherits_roles(self) -> None:
        membership = TenantMembership("tenant-a", frozenset({Role.TENANT_ADMIN}))

        self.assertTrue(membership.permits(Role.OPERATOR))
        self.assertTrue(membership.permits(Role.APPROVER))

    def test_memberships_are_immutable(self) -> None:
        source = {"tenant-a": TenantMembership("tenant-a", frozenset({Role.VIEWER}))}
        principal = Principal(subject="actor-1", issuer="local", memberships=source)
        source.clear()

        self.assertIn("tenant-a", principal.memberships)


if __name__ == "__main__":
    unittest.main()
