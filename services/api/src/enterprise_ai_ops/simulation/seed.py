from enterprise_ai_ops_security.scope import DataPlane, TenantScope

DEMO_SCOPE = TenantScope(
    tenant_id="demo-organization",
    environment_id="demo-environment",
    data_plane=DataPlane.SIMULATION,
)


def seed_demo() -> str:
    DEMO_SCOPE.require_simulation()
    return DEMO_SCOPE.audit_key


if __name__ == "__main__":
    print(f"Seeded simulation scope: {seed_demo()}")
