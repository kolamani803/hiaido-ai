import copy
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Protocol

from jsonschema import ValidationError, validate

from enterprise_ai_ops.connectors.contracts import CapabilityRecord, JsonObject, JsonValue


class CapabilityExecutor(Protocol):
    async def execute(
        self,
        capability: CapabilityRecord,
        input_value: dict[str, JsonValue],
    ) -> dict[str, JsonValue]: ...


def _sample_value(schema: JsonValue) -> JsonValue:
    if not isinstance(schema, dict):
        return None
    value_type = schema.get("type")
    if value_type == "integer":
        return 1
    if value_type == "number":
        return 0.75
    if value_type == "boolean":
        return True
    if value_type == "array":
        return [_sample_object(schema.get("items", {}))]
    if value_type == "object":
        return _sample_object(schema)
    return "synthetic"


def _sample_object(schema: JsonValue) -> JsonValue:
    if not isinstance(schema, dict):
        return {}
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return {}
    required = schema.get("required")
    selected = set(required) if isinstance(required, list) else set(properties)
    return {key: _sample_value(value) for key, value in properties.items() if key in selected}


class SyntheticReadCapabilityExecutor:
    """Schema-shaped deterministic execution; it cannot invoke a live connector."""

    def __init__(self, samples: Mapping[str, JsonObject] | None = None) -> None:
        self._samples: dict[str, JsonObject] = (
            dict(samples)
            if samples is not None
            else {
                "metric.read": {
                    "items": [
                        {
                            "timestamp": "2000-01-01T00:00:00+00:00",
                            "cpu_utilization_percent": 96.0,
                            "memory_utilization_percent": 72.0,
                        }
                    ]
                },
                "record.lookup": {
                    "items": [
                        {
                            "record_key": "service:commerce",
                            "status": "degraded",
                            "simulation": True,
                        }
                    ]
                },
                "record.search": {
                    "items": [
                        {
                            "resource_key": "workload:service",
                            "replicas": 3,
                            "simulation": True,
                        }
                    ]
                },
            }
        )

    async def execute(
        self,
        capability: CapabilityRecord,
        input_value: dict[str, JsonValue],
    ) -> dict[str, JsonValue]:
        del input_value
        if capability.operation.value != "read":
            raise PermissionError("agent execution is read-only")
        configured = self._samples.get(capability.semantic_class)
        if configured is not None:
            configured_sample: JsonObject = copy.deepcopy(configured)
            configured_sample.setdefault(
                "observed_at", datetime(2000, 1, 1, tzinfo=UTC).isoformat()
            )
            return self._validated(configured_sample, capability.output_schema)
        if capability.output_schema is None:
            return {
                "items": [],
                "observed_at": datetime(2000, 1, 1, tzinfo=UTC).isoformat(),
            }
        sampled_value = _sample_object(capability.output_schema)
        sampled_object: JsonObject = sampled_value if isinstance(sampled_value, dict) else {}
        sampled_object.setdefault("observed_at", datetime(2000, 1, 1, tzinfo=UTC).isoformat())
        return self._validated(sampled_object, capability.output_schema)

    @staticmethod
    def _validated(
        value: JsonObject,
        output_schema: JsonObject | None,
    ) -> JsonObject:
        if output_schema is None:
            return value
        try:
            validate(instance=value, schema=output_schema)
        except ValidationError as exc:
            raise ValueError("deterministic execution output violates capability schema") from exc
        return value
