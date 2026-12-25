from datetime import UTC, datetime
from typing import Protocol

from enterprise_ai_ops.connectors.contracts import ConnectorRecord, JsonObject
from enterprise_ai_ops.graph.contracts import (
    NormalizedGraphDiscovery,
    NormalizedGraphRelationship,
    NormalizedGraphResource,
    RelationshipType,
    RelationStatus,
    ResourceClass,
)


class GraphDiscoveryAdapter(Protocol):
    async def discover_graph(self, connector: ConnectorRecord) -> NormalizedGraphDiscovery: ...


class SyntheticGraphAdapter:
    """Generic, deterministic in-process discovery at resource/service granularity."""

    async def discover_graph(self, connector: ConnectorRecord) -> NormalizedGraphDiscovery:
        if not connector.simulation:
            raise PermissionError("synthetic graph adapter is simulation-only")
        observed_at = datetime.now(UTC).replace(microsecond=0)
        provenance: JsonObject = {
            "adapter": connector.adapter_key,
            "connector_id": str(connector.id),
            "simulation": True,
            "method": "in_process_discovery",
        }
        target = "target-primary"
        resource_specs: tuple[tuple[str, str, ResourceClass, JsonObject], ...] = (
            (
                "service:commerce",
                "Commerce service",
                ResourceClass.BUSINESS_SERVICE,
                {"tier": "business"},
            ),
            (
                "workload:service",
                "Service workload",
                ResourceClass.WORKLOAD,
                {"replicas": 3},
            ),
            (
                "target:compute-a",
                "Compute target A",
                ResourceClass.COMPUTE_TARGET,
                {"capacity": 8},
            ),
            (
                "storage:data-a",
                "Data volume A",
                ResourceClass.STORAGE,
                {"media": "persistent"},
            ),
            (
                "dependency:telemetry",
                "Telemetry dependency",
                ResourceClass.DEPENDENCY,
                {"criticality": "supporting"},
            ),
        )
        resources = [
            NormalizedGraphResource(
                resource_key=key,
                target_key=target,
                display_name=name,
                resource_class=resource_class,
                attributes=attributes,
                provenance=provenance,
                source_record={
                    "resource_key": key,
                    "display_name": name,
                    "kind": resource_class.value,
                    "attributes": attributes,
                },
                evidence_reference=f"synthetic://resource/{key}",
                observed_at=observed_at,
                confidence=1.0,
            )
            for key, name, resource_class, attributes in resource_specs
        ]
        relationships = [
            self._relationship(
                source="service:commerce",
                destination="workload:service",
                relation_type=RelationshipType.RUNS_ON,
                status=RelationStatus.CONFIRMED,
                target=target,
                provenance=provenance,
                observed_at=observed_at,
            ),
            self._relationship(
                source="workload:service",
                destination="target:compute-a",
                relation_type=RelationshipType.RUNS_ON,
                status=RelationStatus.CONFIRMED,
                target=target,
                provenance=provenance,
                observed_at=observed_at,
            ),
            self._relationship(
                source="workload:service",
                destination="storage:data-a",
                relation_type=RelationshipType.MOUNTS,
                status=RelationStatus.CONFIRMED,
                target=target,
                provenance=provenance,
                observed_at=observed_at,
            ),
            self._relationship(
                source="workload:service",
                destination="dependency:telemetry",
                relation_type=RelationshipType.DEPENDS_ON,
                status=RelationStatus.INFERRED,
                target=target,
                provenance=provenance,
                observed_at=observed_at,
                confidence=0.8,
            ),
        ]
        return NormalizedGraphDiscovery(resources=resources, relationships=relationships)

    @staticmethod
    def _relationship(
        *,
        source: str,
        destination: str,
        relation_type: RelationshipType,
        status: RelationStatus,
        target: str,
        provenance: JsonObject,
        observed_at: datetime,
        confidence: float = 1.0,
    ) -> NormalizedGraphRelationship:
        return NormalizedGraphRelationship(
            source_resource_key=source,
            destination_resource_key=destination,
            target_key=target,
            relation_type=relation_type,
            relation_status=status,
            provenance=provenance,
            source_record={
                "source": source,
                "destination": destination,
                "type": relation_type.value,
                "status": status.value,
            },
            evidence_reference=f"synthetic://relationship/{source}/{relation_type.value}/{destination}",
            observed_at=observed_at,
            confidence=confidence,
        )


def synthetic_graph_adapter_registry() -> dict[str, GraphDiscoveryAdapter]:
    return {"synthetic": SyntheticGraphAdapter()}
