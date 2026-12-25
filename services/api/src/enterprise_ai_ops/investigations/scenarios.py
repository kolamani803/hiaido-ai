from typing import Final

from enterprise_ai_ops.investigations.contracts import ScenarioDefinition

HIGH_CPU_SCENARIO: Final = ScenarioDefinition(
    key="high_cpu_capacity",
    description=(
        "Diagnose deterministic sustained compute saturation and recommend bounded scaling."
    ),
    aliases=[
        "high cpu",
        "cpu saturation",
        "commerce service high cpu",
        "commerce service degraded",
    ],
    resource_keys=["service:commerce", "workload:service", "target:compute-a"],
    metric_semantic_class="metric.read",
    metric_field="cpu_utilization_percent",
    threshold=90.0,
    comparison="greater_than_or_equal",
    minimum_tasks=3,
    action_operation="set_compute_capacity",
    action_semantic_class="compute.capacity.set",
    action_parameters={"capacity_units": 12},
    action_risk="medium",
    preconditions=[
        {"metric": "cpu_utilization_percent", "operator": "greater_than_or_equal", "value": 90}
    ],
    postconditions=[
        {"metric": "cpu_utilization_percent", "operator": "less_than_or_equal", "value": 70}
    ],
    before_metrics={"cpu_utilization_percent": 96.0, "capacity_units": 8},
    expected_after_metrics={"cpu_utilization_percent": 60.0, "capacity_units": 12},
    expected={"description": "Bounded deterministic simulation; no external system is contacted."},
)


class ScenarioRegistry:
    def __init__(self, scenarios: list[ScenarioDefinition] | None = None) -> None:
        self._scenarios = list(scenarios or [HIGH_CPU_SCENARIO])

    def resolve(self, resource_key: str, query: str | None) -> ScenarioDefinition:
        matches = [
            scenario
            for scenario in self._scenarios
            if scenario.matches_resource(resource_key)
            and (query is None or scenario.matches_query(query))
        ]
        if len(matches) != 1:
            raise LookupError("no deterministic scenario matches the request")
        return matches[0]

    def get(self, key: str) -> ScenarioDefinition:
        scenario = next((item for item in self._scenarios if item.key == key), None)
        if scenario is None:
            raise LookupError("deterministic scenario was not found")
        return scenario

    def list(self) -> list[ScenarioDefinition]:
        return list(self._scenarios)
