from collections.abc import Mapping
from typing import Protocol

from enterprise_ai_ops.connectors.contracts import (
    AdapterDiscovery,
    AdapterServer,
    AdapterTarget,
    ConnectorCreate,
    ConnectorRecord,
    ConnectorTransport,
    JsonObject,
    MCPAnnotations,
    MCPResource,
    MCPTool,
)


class ConnectorAdapter(Protocol):
    @property
    def key(self) -> str: ...

    @property
    def simulation_only(self) -> bool: ...

    async def discover(self, connector: ConnectorRecord) -> AdapterDiscovery: ...


class MCPCompatibleInProcessServer(Protocol):
    async def server_info(self) -> AdapterServer: ...

    async def list_tools(self) -> list[MCPTool]: ...

    async def list_resources(self) -> list[MCPResource]: ...

    async def list_targets(self) -> list[AdapterTarget]: ...


class MCPCompatibleInProcessAdapter:
    """Reference in-process adapter; it never opens a network connection."""

    def __init__(
        self,
        server: MCPCompatibleInProcessServer,
        *,
        simulation_only: bool = True,
    ) -> None:
        self._server = server
        self._simulation_only = simulation_only

    @property
    def key(self) -> str:
        return "in_process_mcp"

    @property
    def simulation_only(self) -> bool:
        return self._simulation_only

    async def discover(self, connector: ConnectorRecord) -> AdapterDiscovery:
        if connector.transport is not ConnectorTransport.IN_PROCESS:
            raise PermissionError(
                "MCP-compatible in-process discovery requires in-process transport"
            )
        if self._simulation_only and not connector.simulation:
            raise PermissionError("simulation adapter cannot run against live connectors")
        return AdapterDiscovery(
            server=await self._server.server_info(),
            tools=await self._server.list_tools(),
            resources=await self._server.list_resources(),
            targets=await self._server.list_targets(),
        )


class SyntheticInProcessServer:
    """Deterministic synthetic MCP-compatible source with five execution targets."""

    async def server_info(self) -> AdapterServer:
        return AdapterServer(
            name="synthetic-operations-source",
            version="1.0.0",
            protocolVersion="2025-06-18",
        )

    async def list_tools(self) -> list[MCPTool]:
        return [
            self._read_tool(
                "retrieve_record",
                "Retrieve one operational record by stable key.",
                "record.lookup",
                "records",
                {
                    "type": "object",
                    "properties": {"record_key": {"type": "string"}},
                    "required": ["record_key"],
                },
            ),
            self._read_tool(
                "search_records",
                "Search operational records using structured filters.",
                "record.search",
                "records",
                {
                    "type": "object",
                    "properties": {
                        "filters": {
                            "type": "object",
                            "additionalProperties": {"type": ["string", "number", "boolean"]},
                        },
                        "limit": {"type": "integer", "minimum": 1, "maximum": 200},
                    },
                },
            ),
            self._read_tool(
                "summarize_metrics",
                "Read aggregate metrics for an execution target.",
                "metric.read",
                "metrics",
                {
                    "type": "object",
                    "properties": {
                        "period": {"type": "string", "pattern": r"^[A-Z0-9-]+$"},
                        "group_by": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                    "required": ["period"],
                },
                {
                    "type": "object",
                    "properties": {
                        "items": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "timestamp": {"type": "string"},
                                    "cpu_utilization_percent": {"type": "number"},
                                    "memory_utilization_percent": {"type": "number"},
                                },
                                "required": [
                                    "timestamp",
                                    "cpu_utilization_percent",
                                    "memory_utilization_percent",
                                ],
                            },
                        }
                    },
                    "required": ["items"],
                },
            ),
            MCPTool(
                name="update_record",
                description="Update one operational record after approval.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "record_key": {"type": "string"},
                        "changes": {"type": "object", "additionalProperties": True},
                    },
                    "required": ["record_key", "changes"],
                },
                outputSchema={
                    "type": "object",
                    "properties": {"updated": {"type": "boolean"}},
                    "required": ["updated"],
                },
                annotations=MCPAnnotations(
                    readOnlyHint=False,
                    destructiveHint=False,
                    idempotentHint=True,
                    openWorldHint=True,
                ),
                _meta={
                    "semantic_class": "record.update",
                    "domain": "records",
                    "target_selector": {"target_key": "target-primary"},
                },
            ),
            MCPTool(
                name="set_compute_capacity",
                description="Set bounded compute capacity in the deterministic simulation.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "capacity_units": {
                            "type": "integer",
                            "minimum": 8,
                            "maximum": 16,
                        },
                    },
                    "required": ["capacity_units"],
                },
                outputSchema={
                    "type": "object",
                    "properties": {
                        "before": {"type": "object"},
                        "after": {"type": "object"},
                        "simulation": {"type": "boolean"},
                    },
                    "required": ["before", "after", "simulation"],
                },
                annotations=MCPAnnotations(
                    readOnlyHint=False,
                    destructiveHint=False,
                    idempotentHint=True,
                    openWorldHint=True,
                ),
                _meta={
                    "semantic_class": "compute.capacity.set",
                    "domain": "compute",
                    "target_selector": {"target_key": "target-primary"},
                    "simulation_only": True,
                },
            ),
            MCPTool(
                name="remove_record",
                description="Remove one operational record from an execution target.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "record_key": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                    "required": ["record_key", "reason"],
                },
                annotations=MCPAnnotations(
                    readOnlyHint=False,
                    destructiveHint=True,
                    idempotentHint=True,
                    openWorldHint=True,
                ),
                _meta={
                    "semantic_class": "record.delete",
                    "domain": "records",
                    "target_selector": {"target_key": "target-archive"},
                },
            ),
        ]

    @staticmethod
    def _read_tool(
        name: str,
        description: str,
        semantic_class: str,
        domain: str,
        input_schema: JsonObject,
        output_schema: JsonObject | None = None,
    ) -> MCPTool:
        return MCPTool(
            name=name,
            description=description,
            inputSchema=input_schema,
            outputSchema=output_schema
            or {
                "type": "object",
                "properties": {"items": {"type": "array", "items": {"type": "object"}}},
            },
            annotations=MCPAnnotations(
                readOnlyHint=True,
                destructiveHint=False,
                idempotentHint=True,
                openWorldHint=False,
            ),
            _meta={
                "semantic_class": semantic_class,
                "domain": domain,
                "target_selector": {
                    "target_key": "target-primary",
                    "scope": "tenant",
                },
            },
        )

    async def list_resources(self) -> list[MCPResource]:
        return [
            MCPResource(
                uri="memory://synthetic/records/schema",
                name="Operational record schema",
                description="A synthetic record-schema reference.",
                mimeType="application/schema+json",
                _meta={"domain": "records"},
            ),
            MCPResource(
                uri="memory://synthetic/metrics/catalog",
                name="Metric catalog",
                description="A synthetic catalog of available aggregate metrics.",
                mimeType="application/json",
                _meta={"domain": "metrics"},
            ),
        ]

    async def list_targets(self) -> list[AdapterTarget]:
        selectors = (
            ("target-primary", "Primary operational target", "primary", "read_write"),
            ("target-analytics", "Analytics execution target", "analytics", "read"),
            ("target-archive", "Archive execution target", "archive", "read_write"),
            ("target-integration", "Integration execution target", "integration", "read"),
            ("target-sandbox", "Sandbox execution target", "sandbox", "read_write"),
        )
        return [
            AdapterTarget(
                key=key,
                display_name=display_name,
                selector_metadata={
                    "target_type": "synthetic_store",
                    "target_id": key,
                    "partition": partition,
                },
                metadata={"allowed_operations": [operation]},
            )
            for key, display_name, partition, operation in selectors
        ]


def synthetic_adapter_registry() -> Mapping[str, ConnectorAdapter]:
    adapter = MCPCompatibleInProcessAdapter(SyntheticInProcessServer(), simulation_only=True)
    return {"synthetic": adapter}


def validate_connector_create(
    value: ConnectorCreate, adapters: Mapping[str, ConnectorAdapter]
) -> None:
    if value.adapter_key not in adapters:
        raise ValueError("connector adapter is not registered")
    if adapters[value.adapter_key].simulation_only and not value.simulation:
        raise PermissionError("adapter is simulation-only")
    if value.simulation and value.transport is not ConnectorTransport.IN_PROCESS:
        raise PermissionError("simulation connectors cannot use a live transport")
