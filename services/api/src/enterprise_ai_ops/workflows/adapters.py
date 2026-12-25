from collections.abc import Mapping
from typing import Protocol

from enterprise_ai_ops.connectors.contracts import ConnectorRecord, JsonObject
from enterprise_ai_ops.investigations.contracts import ScenarioDefinition
from enterprise_ai_ops.workflows.contracts import RemediationProposalRecord


class SimulationRemediationAdapter(Protocol):
    @property
    def key(self) -> str: ...

    @property
    def operation(self) -> str: ...

    @property
    def simulation_only(self) -> bool: ...

    async def read(
        self,
        connector: ConnectorRecord,
        *,
        target_key: str,
        scenario: ScenarioDefinition,
    ) -> JsonObject: ...

    async def execute(
        self,
        connector: ConnectorRecord,
        proposal: RemediationProposalRecord,
        *,
        target_key: str,
        scenario: ScenarioDefinition,
    ) -> tuple[JsonObject, JsonObject]: ...


class SyntheticSimulationRemediationAdapter:
    @property
    def key(self) -> str:
        return "synthetic"

    @property
    def operation(self) -> str:
        return "set_compute_capacity"

    @property
    def simulation_only(self) -> bool:
        return True

    async def read(
        self,
        connector: ConnectorRecord,
        *,
        target_key: str,
        scenario: ScenarioDefinition,
    ) -> JsonObject:
        self._validate(connector, target_key)
        return {
            **scenario.before_metrics,
            "simulation": True,
            "connector_id": str(connector.id),
            "target_key": target_key,
        }

    async def execute(
        self,
        connector: ConnectorRecord,
        proposal: RemediationProposalRecord,
        *,
        target_key: str,
        scenario: ScenarioDefinition,
    ) -> tuple[JsonObject, JsonObject]:
        self._validate(connector, target_key)
        if proposal.operation != self.operation or proposal.operation != scenario.action_operation:
            raise PermissionError("the simulation adapter does not allow this operation")
        if proposal.parameters != scenario.action_parameters:
            raise PermissionError("the simulation adapter requires exact policy parameters")
        after: JsonObject = {
            **scenario.expected_after_metrics,
            "simulation": True,
            "connector_id": str(connector.id),
            "target_key": target_key,
        }
        receipt: JsonObject = {
            "adapter": self.key,
            "operation": proposal.operation,
            "parameters": proposal.parameters,
            "idempotency_key": str(proposal.id),
            "simulation": True,
        }
        return after, receipt

    @staticmethod
    def _validate(connector: ConnectorRecord, target_key: str) -> None:
        if not connector.simulation:
            raise PermissionError("a live connector cannot use the simulation adapter")
        if connector.status.value != "active":
            raise PermissionError("connector is not active")
        if not target_key.strip():
            raise ValueError("target key is required")


def synthetic_remediation_adapter_registry() -> Mapping[str, SimulationRemediationAdapter]:
    adapter = SyntheticSimulationRemediationAdapter()
    return {adapter.key: adapter}
