import unittest
from datetime import UTC, datetime
from uuid import uuid4

from enterprise_ai_ops.connectors.contracts import (
    ConnectorRecord,
    ConnectorStatus,
    ConnectorTransport,
)
from enterprise_ai_ops.investigations.scenarios import HIGH_CPU_SCENARIO
from enterprise_ai_ops.workflows.adapters import SyntheticSimulationRemediationAdapter
from enterprise_ai_ops.workflows.verifier import IndependentSimulationVerifier


class SimulationAdapterPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def test_live_connector_is_rejected_before_read_or_remediation(self) -> None:
        now = datetime.now(UTC)
        connector = ConnectorRecord(
            id=uuid4(),
            tenant_id=uuid4(),
            name="live",
            environment="production",
            simulation=False,
            transport=ConnectorTransport.IN_PROCESS,
            adapter_key="synthetic",
            status=ConnectorStatus.ACTIVE,
            created_at=now,
            updated_at=now,
        )
        with self.assertRaises(PermissionError):
            await SyntheticSimulationRemediationAdapter().read(
                connector,
                target_key="target-primary",
                scenario=HIGH_CPU_SCENARIO,
            )

    def test_independent_verifier_recomputes_failure_and_does_not_trust_report(self) -> None:
        verifier = IndependentSimulationVerifier()
        passed = verifier.verify(
            HIGH_CPU_SCENARIO,
            operation=HIGH_CPU_SCENARIO.action_operation,
            parameters=HIGH_CPU_SCENARIO.action_parameters,
            before={**HIGH_CPU_SCENARIO.before_metrics, "simulation": True},
            after={**HIGH_CPU_SCENARIO.expected_after_metrics, "simulation": True},
        )
        failed = verifier.verify(
            HIGH_CPU_SCENARIO,
            operation=HIGH_CPU_SCENARIO.action_operation,
            parameters=HIGH_CPU_SCENARIO.action_parameters,
            before={**HIGH_CPU_SCENARIO.before_metrics, "simulation": True},
            after={
                **HIGH_CPU_SCENARIO.expected_after_metrics,
                "cpu_utilization_percent": 95.0,
                "simulation": True,
            },
        )
        self.assertTrue(passed.passed)
        self.assertTrue(passed.independent)
        self.assertFalse(failed.passed)
        self.assertIn("cpu_utilization_percent", failed.reason)


if __name__ == "__main__":
    unittest.main()
