import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "security-common" / "src"))

from enterprise_ai_ops_security.scope import DataPlane, TenantScope  # noqa: E402


class SimulationScopeTests(unittest.TestCase):
    def test_live_scope_rejects_simulation_only_operation(self) -> None:
        scope = TenantScope("tenant-a", "production", DataPlane.LIVE)

        with self.assertRaises(PermissionError):
            scope.require_simulation()

    def test_empty_tenant_scope_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            TenantScope("", "production", DataPlane.LIVE)

    def test_scope_key_includes_data_plane_boundary(self) -> None:
        scope = TenantScope("tenant-a", "demo", DataPlane.SIMULATION)

        self.assertEqual(scope.audit_key, "tenant-a:demo:simulation")


if __name__ == "__main__":
    unittest.main()
