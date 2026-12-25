import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "security-common" / "src"))

from enterprise_ai_ops.connectors.adapters import (  # noqa: E402
    MCPCompatibleInProcessAdapter,
    SyntheticInProcessServer,
)
from enterprise_ai_ops.connectors.contracts import (  # noqa: E402
    AdapterDiscovery,
    AdapterServer,
    ConnectorRecord,
    ConnectorStatus,
    ConnectorTransport,
    MCPAnnotations,
    MCPTool,
    Operation,
)
from enterprise_ai_ops.connectors.discovery import (  # noqa: E402
    SchemaValidationError,
    canonical_fingerprint,
    next_manifest_version,
    normalize_discovery,
)


def _connector(*, simulation: bool = True) -> ConnectorRecord:
    from datetime import UTC, datetime
    from uuid import uuid4

    now = datetime.now(UTC)
    return ConnectorRecord(
        id=uuid4(),
        tenant_id=uuid4(),
        name="test",
        environment="test",
        simulation=simulation,
        transport=ConnectorTransport.IN_PROCESS,
        adapter_key="synthetic",
        status=ConnectorStatus.ACTIVE,
        credential_ref=None,
        created_at=now,
        updated_at=now,
    )


def _discovery(tools: list[MCPTool]) -> AdapterDiscovery:
    return AdapterDiscovery(
        server=AdapterServer(
            name="randomized-fixture",
            version="1.0",
            protocolVersion="1",
        ),
        tools=tools,
        targets=[],
    )


class ConnectorDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    def test_unknown_randomized_tool_names_are_classified_without_source_name_matching(
        self,
    ) -> None:
        generator = random.Random(7304)  # noqa: S311 - deterministic test fixture
        names = [f"tool_{generator.getrandbits(128):032x}_{index}" for index in range(8)]
        discovery = _discovery(
            [
                MCPTool(
                    name=name,
                    description="Opaque generated tool",
                    inputSchema={
                        "type": "object",
                        "properties": {"opaque": {"type": "string"}},
                        "required": ["opaque"],
                    },
                    annotations=MCPAnnotations(readOnlyHint=True),
                )
                for name in names
            ]
        )

        normalized = normalize_discovery(discovery)

        self.assertEqual([item.original_tool for item in normalized], names)
        self.assertTrue(all(item.semantic_class == "record.read" for item in normalized))
        self.assertTrue(all(item.operation is Operation.READ for item in normalized))
        self.assertTrue(all(item.domain == "general" for item in normalized))
        self.assertTrue(
            all(
                item.input_schema
                == {
                    "type": "object",
                    "properties": {"opaque": {"type": "string"}},
                    "required": ["opaque"],
                }
                for item in normalized
            )
        )

    def test_invalid_schema_is_rejected(self) -> None:
        discovery = _discovery(
            [
                MCPTool(
                    name="opaque",
                    inputSchema={
                        "type": "object",
                        "properties": {"broken": {"type": "not-a-json-schema-type"}},
                    },
                )
            ]
        )

        with self.assertRaises(SchemaValidationError):
            normalize_discovery(discovery)

    async def test_synthetic_adapter_has_five_targets_and_preserves_selectors(self) -> None:
        adapter = MCPCompatibleInProcessAdapter(SyntheticInProcessServer())

        discovery = await adapter.discover(_connector())
        normalized = normalize_discovery(discovery)

        self.assertEqual(len(discovery.targets), 5)
        self.assertTrue(any(discovery.resources))
        target = next(item for item in discovery.targets if item.key == "target-primary")
        self.assertEqual(
            target.selector_metadata,
            {
                "target_type": "synthetic_store",
                "target_id": "target-primary",
                "partition": "primary",
            },
        )
        update = next(item for item in normalized if item.original_tool == "update_record")
        self.assertEqual(
            update.target_selector_metadata,
            {"target_key": "target-primary"},
        )
        self.assertEqual(update.original_server, "synthetic-operations-source")
        self.assertEqual(update.operation, Operation.WRITE)

    async def test_simulation_adapter_rejects_live_connector(self) -> None:
        adapter = MCPCompatibleInProcessAdapter(SyntheticInProcessServer())

        with self.assertRaises(PermissionError):
            await adapter.discover(_connector(simulation=False))

    def test_canonical_fingerprint_detects_drift_and_increments_version(self) -> None:
        first = _discovery(
            [
                MCPTool(
                    name="opaque-tool",
                    inputSchema={
                        "type": "object",
                        "properties": {"value": {"type": "string"}},
                    },
                )
            ]
        )
        changed = _discovery(
            [
                MCPTool(
                    name="opaque-tool",
                    inputSchema={
                        "type": "object",
                        "properties": {"value": {"type": "integer"}},
                    },
                )
            ]
        )
        first_fingerprint = canonical_fingerprint(first)
        changed_fingerprint = canonical_fingerprint(changed)

        self.assertNotEqual(first_fingerprint, changed_fingerprint)
        self.assertEqual(next_manifest_version(None, None, first_fingerprint), 1)
        self.assertEqual(
            next_manifest_version(1, first_fingerprint, first_fingerprint),
            1,
        )
        self.assertEqual(
            next_manifest_version(1, first_fingerprint, changed_fingerprint),
            2,
        )


if __name__ == "__main__":
    unittest.main()
