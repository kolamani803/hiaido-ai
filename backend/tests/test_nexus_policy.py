import unittest
from nexus_core.contracts import ActionProposal, RiskLevel
from nexus_core.policy import IntegrationPolicy, PolicyEngine, Principal

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.engine = PolicyEngine()
        self.principal = Principal("tenant-a", "user-a", frozenset({"integrations:invoke", "actions:propose"}))
        self.integration = IntegrationPolicy("tenant-a", "mcp-1", True, True, frozenset({"list_pods", "restart_pod"}), "approval_required", True, False)

    def proposal(self, **changes):
        values = dict(tenant_id="tenant-a", actor_id="user-a", integration_id="mcp-1",
                      tool_name="list_pods", arguments={}, risk=RiskLevel.READ,
                      rationale="Inspect workload state", idempotency_key="idempotency-123")
        values.update(changes)
        return ActionProposal(**values)

    def test_read_tool_allowed(self):
        decision = self.engine.evaluate(self.principal, self.integration, self.proposal())
        self.assertTrue(decision.allowed)
        self.assertFalse(decision.requires_approval)

    def test_cross_tenant_denied(self):
        decision = self.engine.evaluate(self.principal, self.integration, self.proposal(tenant_id="tenant-b"))
        self.assertFalse(decision.allowed)

    def test_unapproved_tool_denied(self):
        decision = self.engine.evaluate(self.principal, self.integration, self.proposal(tool_name="delete_namespace"))
        self.assertFalse(decision.allowed)

    def test_write_requires_approval(self):
        decision = self.engine.evaluate(self.principal, self.integration,
            self.proposal(tool_name="restart_pod", risk=RiskLevel.MEDIUM))
        self.assertTrue(decision.allowed)
        self.assertTrue(decision.requires_approval)

    def test_destructive_denied_without_elevated_approval_permission(self):
        decision = self.engine.evaluate(self.principal, self.integration,
            self.proposal(tool_name="restart_pod", risk=RiskLevel.DESTRUCTIVE))
        self.assertFalse(decision.allowed)

if __name__ == "__main__":
    unittest.main()
