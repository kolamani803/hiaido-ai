from collections.abc import Mapping

from enterprise_ai_ops.connectors.contracts import JsonObject, JsonValue
from enterprise_ai_ops.investigations.contracts import ScenarioDefinition
from enterprise_ai_ops.workflows.contracts import WorkflowVerification


class IndependentSimulationVerifier:
    """Recomputes deterministic policy expectations without relying on agent evidence."""

    def verify(
        self,
        scenario: ScenarioDefinition,
        *,
        operation: str,
        parameters: JsonObject,
        before: JsonObject,
        after: JsonObject,
    ) -> WorkflowVerification:
        reasons: list[str] = []
        checked: list[JsonObject] = []
        if operation != scenario.action_operation:
            reasons.append("operation differs from the policy-approved operation")
        if parameters != scenario.action_parameters:
            reasons.append("parameters differ from the exact policy parameters")
        for condition in scenario.preconditions:
            passed = _matches(before, condition)
            checked.append({**condition, "phase": "pre", "passed": passed})
            if not passed:
                reasons.append(f"precondition failed: {condition}")
        for condition in scenario.postconditions:
            passed = _matches(after, condition)
            checked.append({**condition, "phase": "post", "passed": passed})
            if not passed:
                reasons.append(f"postcondition failed: {condition}")
        for key, expected in scenario.expected_after_metrics.items():
            if after.get(key) != expected:
                reasons.append(
                    f"independent expected value mismatch for {key}: "
                    f"expected {expected!r}, observed {after.get(key)!r}"
                )
        passed = not reasons and _simulation_labels(before, after)
        if not _simulation_labels(before, after):
            reasons.append("simulation evidence labels are missing")
        return WorkflowVerification(
            verifier="independent-policy-recompute",
            independent=True,
            passed=passed,
            checked_postconditions=checked,
            reason="Independent pre/postcondition recomputation passed."
            if passed
            else "; ".join(reasons),
        )


def _simulation_labels(before: JsonObject, after: JsonObject) -> bool:
    return before.get("simulation") is True and after.get("simulation") is True


def _matches(values: Mapping[str, JsonValue], condition: JsonObject) -> bool:
    metric = condition.get("metric")
    operator = condition.get("operator")
    expected = condition.get("value")
    if not isinstance(metric, str) or not isinstance(operator, str):
        return False
    actual = values.get(metric)
    if not isinstance(actual, (int, float)) or isinstance(actual, bool):
        return False
    if not isinstance(expected, (int, float)) or isinstance(expected, bool):
        return False
    number = float(expected)
    observed = float(actual)
    if operator == "greater_than_or_equal":
        return observed >= number
    if operator == "less_than_or_equal":
        return observed <= number
    return False
