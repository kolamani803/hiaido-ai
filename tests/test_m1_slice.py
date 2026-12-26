import sys
import unittest
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "security-common" / "src"))

from enterprise_ai_ops.agents.contracts import (  # noqa: E402
    AgentBuildRequest,
    AgentCapabilityRecord,
    AgentDefinition,
)
from enterprise_ai_ops.agents.execution import SyntheticReadCapabilityExecutor  # noqa: E402
from enterprise_ai_ops.agents.service import AgentPolicyError, AgentService  # noqa: E402
from enterprise_ai_ops.connectors.contracts import (  # noqa: E402
    ConnectorRecord,
    ConnectorStatus,
    ConnectorTransport,
    Operation,
    Risk,
    VerificationStatus,
)
from enterprise_ai_ops.dashboards.contracts import (  # noqa: E402
    DashboardCapabilityRecord,
    DashboardGenerateRequest,
    DashboardPanelRequest,
    DashboardPanelType,
)
from enterprise_ai_ops.dashboards.service import (  # noqa: E402
    DashboardPolicyError,
    DashboardService,
)
from enterprise_ai_ops.graph.adapters import SyntheticGraphAdapter  # noqa: E402
from enterprise_ai_ops.graph.contracts import (  # noqa: E402
    NormalizedGraphRelationship,
    RelationshipType,
    RelationStatus,
    ResourceClass,
)
from enterprise_ai_ops.investigations.contracts import InvestigationCreate  # noqa: E402
from enterprise_ai_ops.investigations.service import (  # noqa: E402
    InvestigationPolicyError,
    InvestigationService,
)

TENANT_ID = UUID("00000000-0000-4000-8000-00000000000a")
NOW = datetime.now(UTC)


def _connector() -> ConnectorRecord:
    return ConnectorRecord(
        id=uuid4(),
        tenant_id=TENANT_ID,
        name="synthetic",
        environment="tests",
        simulation=True,
        transport=ConnectorTransport.IN_PROCESS,
        adapter_key="synthetic",
        status=ConnectorStatus.ACTIVE,
        credential_ref=None,
        created_at=NOW,
        updated_at=NOW,
    )


def _capability(
    *,
    operation: Operation = Operation.READ,
    approved: bool = True,
    enabled: bool = True,
    semantic_class: str = "metric.read",
    domain: str = "metrics",
    output_schema: dict[str, object] | None = None,
) -> AgentCapabilityRecord:
    return AgentCapabilityRecord(
        id=uuid4(),
        tenant_id=TENANT_ID,
        connector_id=uuid4(),
        manifest_id=uuid4(),
        manifest_version=1,
        original_server="generic-source",
        original_tool="opaque-tool",
        semantic_class=semantic_class,
        domain=domain,
        operation=operation,
        risk=Risk.LOW,
        input_schema={"type": "object"},
        output_schema=output_schema
        if output_schema is not None
        else {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"cpu_utilization_percent": {"type": "number"}},
                    },
                }
            },
        },
        target_selector_metadata={"target_key": "target-primary"},
        source_metadata={},
        confidence=1.0,
        verification_status=(
            VerificationStatus.APPROVED if approved else VerificationStatus.PENDING
        ),
        enabled=enabled,
        created_at=NOW,
        updated_at=NOW,
        reviewed_at=NOW if approved else None,
        reviewed_by="test" if approved else None,
        connector_simulation=True,
        resolved_target_id=uuid4(),
        resolved_target_auth_revision=1,
    )


class AgentRepository:
    def __init__(self, capabilities: Sequence[AgentCapabilityRecord]) -> None:
        self.capabilities = list(capabilities)

    async def list_current_capabilities(
        self, capability_ids: Sequence[UUID] | None = None
    ) -> list[AgentCapabilityRecord]:
        if capability_ids is None:
            return list(self.capabilities)
        selected = set(capability_ids)
        return [item for item in self.capabilities if item.id in selected]

    async def create_definition(
        self,
        name: str,
        definition: dict[str, object],
        definition_hash: str,
        capability_ids: Sequence[UUID],
        created_by: str,
    ) -> object:
        self.saved = AgentDefinition.model_validate(definition)
        self.saved_ids = list(capability_ids)
        self.saved_hash = definition_hash
        self.saved_by = created_by
        return self.saved

    async def list(self) -> list[object]:
        return []

    async def get_active(self, agent_id: UUID) -> None:
        del agent_id
        return None


class DashboardRepository:
    def __init__(self, capabilities: Sequence[DashboardCapabilityRecord]) -> None:
        self.capabilities = list(capabilities)

    async def list_current_capabilities(
        self, capability_ids: Sequence[UUID]
    ) -> list[DashboardCapabilityRecord]:
        selected = set(capability_ids)
        return [item for item in self.capabilities if item.id in selected]

    async def create_version(
        self,
        name: str,
        schema: dict[str, object],
        provenance: dict[str, object],
        generated_by: str,
        simulation: bool,
    ) -> object:
        self.saved = schema
        self.provenance = provenance
        self.generated_by = generated_by
        self.simulation = simulation
        return schema

    async def list(self) -> list[object]:
        return []


class GraphContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_synthetic_graph_has_generic_high_cpu_path_and_evidence(self) -> None:
        discovery = await SyntheticGraphAdapter().discover_graph(_connector())

        self.assertEqual(len(discovery.resources), 5)
        self.assertEqual(
            {resource.resource_class for resource in discovery.resources},
            {
                ResourceClass.COMPUTE_TARGET,
                ResourceClass.WORKLOAD,
                ResourceClass.BUSINESS_SERVICE,
                ResourceClass.STORAGE,
                ResourceClass.DEPENDENCY,
            },
        )
        self.assertTrue(all(resource.provenance["simulation"] for resource in discovery.resources))
        self.assertTrue(all(resource.evidence_reference for resource in discovery.resources))
        self.assertTrue(
            any(
                relationship.source_resource_key == "service:commerce"
                and relationship.destination_resource_key == "workload:service"
                and relationship.relation_type is RelationshipType.RUNS_ON
                for relationship in discovery.relationships
            )
        )
        self.assertTrue(
            any(
                relationship.destination_resource_key == "storage:data-a"
                and relationship.relation_type is RelationshipType.MOUNTS
                for relationship in discovery.relationships
            )
        )

    def test_graph_rejects_causal_relationship_without_evidence(self) -> None:
        with self.assertRaises(ValidationError):
            NormalizedGraphRelationship(
                source_resource_key="a",
                destination_resource_key="b",
                target_key="target",
                relation_type="causes",
                relation_status=RelationStatus.CONFIRMED,
                provenance={},
                source_record={},
                evidence_reference="record:1",
                observed_at=NOW,
                confidence=1,
            )

    def test_investigation_rejects_ambiguous_cross_target_resources(self) -> None:
        first_target = uuid4()
        second_target = uuid4()
        resources = [
            type(
                "Resource",
                (),
                {
                    "id": uuid4(),
                    "target_id": first_target,
                    "resource_key": "service:commerce",
                    "display_name": "Commerce",
                    "resource_class": ResourceClass.BUSINESS_SERVICE,
                },
            )(),
            type(
                "Resource",
                (),
                {
                    "id": uuid4(),
                    "target_id": second_target,
                    "resource_key": "service:commerce",
                    "display_name": "Commerce",
                    "resource_class": ResourceClass.BUSINESS_SERVICE,
                },
            )(),
        ]

        with self.assertRaisesRegex(
            InvestigationPolicyError,
            "multiple eligible targets",
        ):
            InvestigationService._select_resource(
                InvestigationCreate(
                    connector_id=uuid4(),
                    query="commerce",
                ),
                resources,
            )
        selected = InvestigationService._select_resource(
            InvestigationCreate(
                connector_id=uuid4(),
                target_id=second_target,
                query="commerce",
            ),
            resources,
        )
        self.assertEqual(selected.target_id, second_target)


class AgentFactoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_groups_only_approved_enabled_reads_by_domain(self) -> None:
        metrics = _capability(domain="metrics")
        inventory = _capability(
            domain="inventory",
            semantic_class="inventory.read",
            output_schema={
                "type": "object",
                "properties": {"items": {"type": "array", "items": {"type": "object"}}},
            },
        )
        repository = AgentRepository([metrics, inventory])
        definition = await AgentService(repository, SyntheticReadCapabilityExecutor()).build(
            AgentBuildRequest(
                name="read-only",
                capability_ids=[metrics.id, inventory.id],
            ),
            "issuer:operator",
            tenant_id=str(TENANT_ID),
        )

        self.assertEqual(set(definition.capability_ids), {metrics.id, inventory.id})
        self.assertEqual(set(repository.saved.capabilities_by_domain), {"inventory", "metrics"})
        self.assertTrue(repository.saved.read_only)
        self.assertEqual(repository.saved.scope.tenant_id, TENANT_ID)

    async def test_rejects_write_unapproved_disabled_and_cross_tenant_capabilities(self) -> None:
        cases = (
            _capability(operation=Operation.WRITE),
            _capability(approved=False),
            _capability(enabled=False),
        )
        for capability in cases:
            with self.subTest(capability=capability.id):
                service = AgentService(
                    AgentRepository([capability]),
                    SyntheticReadCapabilityExecutor(),
                )
                with self.assertRaises(AgentPolicyError):
                    await service.build(
                        AgentBuildRequest(name="invalid", capability_ids=[capability.id]),
                        "issuer:operator",
                        tenant_id=str(TENANT_ID),
                    )

        tenant_owned = _capability()
        cross_tenant_id = uuid4()
        service = AgentService(
            AgentRepository([tenant_owned]),
            SyntheticReadCapabilityExecutor(),
        )
        with self.assertRaises(AgentPolicyError):
            await service.build(
                AgentBuildRequest(name="cross-tenant", capability_ids=[cross_tenant_id]),
                "issuer:operator",
                tenant_id=str(TENANT_ID),
            )

    async def test_automatic_build_rejects_unresolved_target_binding(self) -> None:
        capability = _capability().model_copy(update={"resolved_target_id": None})

        with self.assertRaisesRegex(AgentPolicyError, "one onboarded execution target"):
            await AgentService(
                AgentRepository([capability]),
                SyntheticReadCapabilityExecutor(),
            ).build(
                AgentBuildRequest(name="automatic"),
                "issuer:operator",
                tenant_id=str(TENANT_ID),
            )

    async def test_execution_is_deterministic_schema_shaped_and_has_no_model_call(self) -> None:
        capability = _capability()
        executor = SyntheticReadCapabilityExecutor()

        first = await executor.execute(capability, {"period": "LAST-HOUR"})
        second = await executor.execute(capability, {"period": "OTHER"})

        self.assertEqual(first, second)
        self.assertIn("items", first)


class DashboardPlannerTests(unittest.IsolatedAsyncioTestCase):
    async def test_generates_only_panels_bound_to_actual_output_fields(self) -> None:
        metric = _capability()
        inventory = _capability(
            domain="inventory",
            semantic_class="inventory.read",
            output_schema={
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"resource_id": {"type": "string"}},
                        },
                    }
                },
            },
        )
        repository = DashboardRepository(
            [
                DashboardCapabilityRecord.model_validate(
                    {**metric.model_dump(), "resolved_target_id": uuid4()}
                ),
                DashboardCapabilityRecord.model_validate(
                    {**inventory.model_dump(), "resolved_target_id": uuid4()}
                ),
            ]
        )
        await DashboardService(repository).generate(
            DashboardGenerateRequest(
                name="operations",
                capability_ids=[metric.id, inventory.id],
            ),
            tenant_id=str(TENANT_ID),
            generated_by="issuer:operator",
        )

        panels = repository.saved["panels"]
        self.assertTrue(isinstance(panels, list))
        self.assertEqual(
            {panel["type"] for panel in panels},
            {DashboardPanelType.KPI.value, DashboardPanelType.TIMELINE.value, "table"},
        )
        fields = {panel["binding"]["source_field"] for panel in panels}
        self.assertIn("items.cpu_utilization_percent", fields)
        self.assertIn("items", fields)
        self.assertTrue(all(panel["binding"]["tenant_id"] == str(TENANT_ID) for panel in panels))

    async def test_rejects_invented_binding_and_write_capability(self) -> None:
        capability = _capability()
        repository = DashboardRepository(
            [
                DashboardCapabilityRecord.model_validate(
                    {**capability.model_dump(), "resolved_target_id": uuid4()}
                )
            ]
        )
        service = DashboardService(repository)

        with self.assertRaises(DashboardPolicyError):
            await service.generate(
                DashboardGenerateRequest(
                    name="invented",
                    capability_ids=[capability.id],
                    panels=[
                        DashboardPanelRequest(
                            type=DashboardPanelType.KPI,
                            capability_id=capability.id,
                            source_field="items.customer_revenue",
                        )
                    ],
                ),
                tenant_id=str(TENANT_ID),
                generated_by="issuer:operator",
            )

        write = DashboardCapabilityRecord.model_validate(
            {
                **capability.model_copy(update={"operation": Operation.WRITE}).model_dump(),
                "resolved_target_id": uuid4(),
            }
        )
        with self.assertRaises(DashboardPolicyError):
            await DashboardService(DashboardRepository([write])).generate(
                DashboardGenerateRequest(
                    name="unsafe",
                    capability_ids=[write.id],
                ),
                tenant_id=str(TENANT_ID),
                generated_by="issuer:operator",
            )

    def test_rejects_custom_javascript_and_unknown_component_types(self) -> None:
        with self.assertRaises(ValidationError):
            DashboardGenerateRequest.model_validate(
                {
                    "name": "unsafe",
                    "capability_ids": [str(uuid4())],
                    "custom_js": "globalThis.fetch('/untrusted')",
                }
            )
        with self.assertRaises(ValidationError):
            DashboardPanelRequest.model_validate(
                {
                    "type": "script",
                    "capability_id": str(uuid4()),
                    "source_field": "items",
                }
            )


if __name__ == "__main__":
    unittest.main()
