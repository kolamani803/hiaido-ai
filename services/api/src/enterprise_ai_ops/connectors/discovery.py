import hashlib
import json
import math
import re
from collections.abc import Mapping
from typing import cast

from enterprise_ai_ops.connectors.contracts import (
    AdapterDiscovery,
    JsonObject,
    JsonValue,
    NormalizedCapability,
    Operation,
    Risk,
)

_SCHEMA_TYPES = frozenset({"array", "boolean", "integer", "null", "number", "object", "string"})
_TOKEN = re.compile(r"^[a-z][a-z0-9_.-]*$")
_DIRECTIVE_ARRAYS = frozenset({"allOf", "anyOf", "oneOf", "prefixItems"})
_SCHEMA_MAPS = frozenset(
    {"properties", "patternProperties", "$defs", "definitions", "dependentSchemas"}
)
_SCHEMA_VALUES = frozenset(
    {
        "additionalItems",
        "additionalProperties",
        "contains",
        "contentSchema",
        "else",
        "if",
        "items",
        "not",
        "propertyNames",
        "then",
        "unevaluatedItems",
        "unevaluatedProperties",
    }
)


class SchemaValidationError(ValueError):
    pass


def _json_value(value: object, path: str) -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise SchemaValidationError(f"{path} contains a non-finite JSON number")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _json_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise SchemaValidationError(f"{path} contains a non-string object key")
            _json_value(item, f"{path}.{key}")
        return
    raise SchemaValidationError(f"{path} contains a non-JSON value")


def _schema_boolean(schema: bool, path: str) -> None:
    del schema, path


def validate_json_schema(schema: object, path: str = "schema") -> JsonObject:
    if isinstance(schema, bool):
        _schema_boolean(schema, path)
        raise SchemaValidationError(f"{path} must be a JSON Schema object, not a boolean")
    if not isinstance(schema, dict):
        raise SchemaValidationError(f"{path} must be a JSON object")
    _json_value(schema, path)
    _validate_schema_keywords(cast(dict[str, JsonValue], schema), path)
    return cast(JsonObject, schema)


def _validate_schema_keywords(schema: Mapping[str, JsonValue], path: str) -> None:
    schema_type = schema.get("type")
    if schema_type is not None:
        declared = schema_type if isinstance(schema_type, list) else [schema_type]
        if not declared or any(
            not isinstance(value, str) or value not in _SCHEMA_TYPES for value in declared
        ):
            raise SchemaValidationError(f"{path}.type is invalid")

    for keyword in ("required",):
        value = schema.get(keyword)
        if value is not None and (
            not isinstance(value, list)
            or any(not isinstance(item, str) for item in value)
            or len(set(cast(list[str], value))) != len(value)
        ):
            raise SchemaValidationError(f"{path}.{keyword} must contain unique strings")

    enum = schema.get("enum")
    if enum is not None and not isinstance(enum, list):
        raise SchemaValidationError(f"{path}.enum must be an array")

    for keyword in _SCHEMA_MAPS:
        value = schema.get(keyword)
        if value is not None:
            if not isinstance(value, dict):
                raise SchemaValidationError(f"{path}.{keyword} must be an object")
            for name, child in value.items():
                validate_json_schema(child, f"{path}.{keyword}.{name}")

    for keyword in _SCHEMA_VALUES:
        value = schema.get(keyword)
        if value is not None and not isinstance(value, bool):
            validate_json_schema(value, f"{path}.{keyword}")

    for keyword in _DIRECTIVE_ARRAYS:
        value = schema.get(keyword)
        if value is not None:
            if not isinstance(value, list) or not value:
                raise SchemaValidationError(f"{path}.{keyword} must be a non-empty array")
            for index, child in enumerate(value):
                validate_json_schema(child, f"{path}.{keyword}[{index}]")

    pattern = schema.get("pattern")
    if pattern is not None:
        if not isinstance(pattern, str):
            raise SchemaValidationError(f"{path}.pattern must be a string")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise SchemaValidationError(
                f"{path}.pattern is not a valid regular expression"
            ) from exc

    for keyword in (
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "minProperties",
        "maxProperties",
    ):
        value = schema.get(keyword)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 0
        ):
            raise SchemaValidationError(f"{path}.{keyword} must be a non-negative integer")

    for keyword in (
        "exclusiveMaximum",
        "exclusiveMinimum",
        "maximum",
        "minimum",
        "multipleOf",
    ):
        value = schema.get(keyword)
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            raise SchemaValidationError(f"{path}.{keyword} must be numeric")
        if keyword == "multipleOf" and value is not None and cast(float, value) <= 0:
            raise SchemaValidationError(f"{path}.multipleOf must be greater than zero")

    ref = schema.get("$ref")
    if ref is not None and not isinstance(ref, str):
        raise SchemaValidationError(f"{path}.$ref must be a string")

    title = schema.get("title")
    if title is not None and not isinstance(title, str):
        raise SchemaValidationError(f"{path}.title must be a string")


def _metadata_token(metadata: Mapping[str, JsonValue], name: str, fallback: str) -> str:
    value = metadata.get(name)
    if value is None:
        return fallback
    if not isinstance(value, str) or not _TOKEN.fullmatch(value):
        raise SchemaValidationError(f"tool metadata {name} must be a lower-case token")
    return value


def normalize_discovery(discovery: AdapterDiscovery) -> list[NormalizedCapability]:
    normalized: list[NormalizedCapability] = []
    seen_tools: set[str] = set()
    for tool in discovery.tools:
        if tool.name in seen_tools:
            raise SchemaValidationError("discovery contains duplicate tool names")
        seen_tools.add(tool.name)

        input_schema = validate_json_schema(tool.input_schema, f"tool {tool.name} inputSchema")
        output_schema = (
            validate_json_schema(tool.output_schema, f"tool {tool.name} outputSchema")
            if tool.output_schema is not None
            else None
        )
        read_only = tool.annotations.read_only_hint is True
        operation = Operation.READ if read_only else Operation.WRITE
        semantic_class = _metadata_token(
            tool.metadata,
            "semantic_class",
            "record.read" if read_only else "record.write",
        )
        domain = _metadata_token(tool.metadata, "domain", "general")

        selector = tool.metadata.get("target_selector", {})
        if not isinstance(selector, dict):
            raise SchemaValidationError(f"tool {tool.name} target_selector must be an object")
        confidence = 0.6
        if tool.annotations.read_only_hint is not None:
            confidence += 0.2
        if "semantic_class" in tool.metadata:
            confidence += 0.1
        if "domain" in tool.metadata:
            confidence += 0.1

        if operation is Operation.READ:
            risk = Risk.LOW
        elif tool.annotations.destructive_hint is True:
            risk = Risk.HIGH
        else:
            risk = Risk.MEDIUM

        normalized.append(
            NormalizedCapability(
                original_server=discovery.server.name,
                original_tool=tool.name,
                semantic_class=semantic_class,
                domain=domain,
                operation=operation,
                risk=risk,
                input_schema=input_schema,
                output_schema=output_schema,
                target_selector_metadata=selector,
                source_metadata=tool.metadata,
                confidence=confidence,
            )
        )
    return normalized


def canonical_discovery(discovery: AdapterDiscovery) -> JsonObject:
    return cast(
        JsonObject,
        discovery.model_dump(mode="json", by_alias=True, exclude_none=True),
    )


def canonical_fingerprint(discovery: AdapterDiscovery) -> str:
    encoded = json.dumps(
        canonical_discovery(discovery),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def next_manifest_version(
    previous_version: int | None,
    previous_fingerprint: str | None,
    fingerprint: str,
) -> int:
    if previous_version is None:
        return 1
    if previous_fingerprint == fingerprint:
        return previous_version
    return previous_version + 1
