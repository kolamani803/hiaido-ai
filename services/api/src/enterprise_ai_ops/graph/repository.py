import json
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.connectors.contracts import ConnectorRecord, JsonObject
from enterprise_ai_ops.graph.contracts import (
    GraphEvidence,
    GraphIngestResult,
    GraphNeighbor,
    GraphRelationshipRecord,
    GraphResourceRecord,
    NormalizedGraphDiscovery,
    RelationStatus,
    ResourceClass,
)


class GraphRepository(Protocol):
    async def ingest(
        self,
        connector: ConnectorRecord,
        discovery: NormalizedGraphDiscovery,
    ) -> GraphIngestResult: ...

    async def list_resources(
        self,
        connector_id: UUID | None,
        resource_class: ResourceClass | None,
    ) -> list[GraphResourceRecord]: ...

    async def neighbors(
        self,
        resource_id: UUID,
        *,
        max_depth: int,
        minimum_confidence: float,
        statuses: set[RelationStatus],
    ) -> list[GraphNeighbor]: ...


def _json(value: JsonObject | object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class PostgresGraphRepository:
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        self._session = session
        self._tenant_id = tenant_id

    async def _connector_targets(self, connector_id: UUID) -> dict[str, UUID]:
        result = await self._session.execute(
            text(
                """
                SELECT id, target_key
                FROM execution_target
                WHERE tenant_id = :tenant_id AND connector_id = :connector_id
                """
            ),
            {"tenant_id": self._tenant_id, "connector_id": connector_id},
        )
        return {str(row.target_key): UUID(str(row.id)) for row in result.mappings()}

    async def ingest(
        self,
        connector: ConnectorRecord,
        discovery: NormalizedGraphDiscovery,
    ) -> GraphIngestResult:
        targets = await self._connector_targets(connector.id)
        resource_ids: dict[tuple[UUID, str], UUID] = {}
        resources_ingested = 0
        relationships_ingested = 0
        evidence_ingested = 0
        for resource in discovery.resources:
            target_id = targets.get(resource.target_key)
            if target_id is None:
                raise ValueError(f"graph target {resource.target_key!r} is not discovered")
            result = await self._session.execute(
                text(
                    """
                    INSERT INTO graph_resource (
                        id, tenant_id, connector_id, target_id, resource_key,
                        display_name, resource_class, attributes, provenance,
                        source_record, observed_at, confidence
                    )
                    VALUES (
                        :id, :tenant_id, :connector_id, :target_id, :resource_key,
                        :display_name, :resource_class, CAST(:attributes AS jsonb),
                        CAST(:provenance AS jsonb), CAST(:source_record AS jsonb),
                        :observed_at, :confidence
                    )
                    ON CONFLICT (tenant_id, connector_id, target_id, resource_key)
                    DO UPDATE SET
                        display_name = EXCLUDED.display_name,
                        resource_class = EXCLUDED.resource_class,
                        attributes = EXCLUDED.attributes,
                        provenance = EXCLUDED.provenance,
                        source_record = EXCLUDED.source_record,
                        observed_at = EXCLUDED.observed_at,
                        ingested_at = CURRENT_TIMESTAMP,
                        confidence = EXCLUDED.confidence
                    RETURNING id
                    """
                ),
                {
                    "id": uuid4(),
                    "tenant_id": self._tenant_id,
                    "connector_id": connector.id,
                    "target_id": target_id,
                    "resource_key": resource.resource_key,
                    "display_name": resource.display_name,
                    "resource_class": resource.resource_class.value,
                    "attributes": _json(resource.attributes),
                    "provenance": _json(resource.provenance),
                    "source_record": _json(resource.source_record),
                    "observed_at": resource.observed_at,
                    "confidence": resource.confidence,
                },
            )
            resource_id = UUID(str(result.scalar_one()))
            resource_ids[(target_id, resource.resource_key)] = resource_id
            await self._upsert_evidence(
                connector_id=connector.id,
                target_id=target_id,
                resource_id=resource_id,
                relationship_id=None,
                subject_type="resource",
                reference=resource.evidence_reference,
                provenance=resource.provenance,
                source_record=resource.source_record,
                observed_at=resource.observed_at,
                confidence=resource.confidence,
            )
            resources_ingested += 1
            evidence_ingested += 1

        for relationship in discovery.relationships:
            target_id = targets.get(relationship.target_key)
            if target_id is None:
                raise ValueError(f"graph target {relationship.target_key!r} is not discovered")
            source_id = resource_ids.get((target_id, relationship.source_resource_key))
            destination_id = resource_ids.get((target_id, relationship.destination_resource_key))
            if source_id is None or destination_id is None:
                raise ValueError("relationship endpoints must be present in graph discovery")
            result = await self._session.execute(
                text(
                    """
                    INSERT INTO graph_relationship (
                        id, tenant_id, connector_id, target_id, source_resource_id,
                        destination_resource_id, relation_type, relation_status,
                        provenance, source_record, observed_at, confidence
                    )
                    VALUES (
                        :id, :tenant_id, :connector_id, :target_id, :source_resource_id,
                        :destination_resource_id, :relation_type, :relation_status,
                        CAST(:provenance AS jsonb), CAST(:source_record AS jsonb),
                        :observed_at, :confidence
                    )
                    ON CONFLICT (
                        tenant_id, connector_id, target_id, source_resource_id,
                        destination_resource_id, relation_type
                    )
                    DO UPDATE SET
                        relation_status = EXCLUDED.relation_status,
                        provenance = EXCLUDED.provenance,
                        source_record = EXCLUDED.source_record,
                        observed_at = EXCLUDED.observed_at,
                        ingested_at = CURRENT_TIMESTAMP,
                        confidence = EXCLUDED.confidence
                    RETURNING id
                    """
                ),
                {
                    "id": uuid4(),
                    "tenant_id": self._tenant_id,
                    "connector_id": connector.id,
                    "target_id": target_id,
                    "source_resource_id": source_id,
                    "destination_resource_id": destination_id,
                    "relation_type": relationship.relation_type.value,
                    "relation_status": relationship.relation_status.value,
                    "provenance": _json(relationship.provenance),
                    "source_record": _json(relationship.source_record),
                    "observed_at": relationship.observed_at,
                    "confidence": relationship.confidence,
                },
            )
            relationship_id = UUID(str(result.scalar_one()))
            await self._upsert_evidence(
                connector_id=connector.id,
                target_id=target_id,
                resource_id=None,
                relationship_id=relationship_id,
                subject_type="relationship",
                reference=relationship.evidence_reference,
                provenance=relationship.provenance,
                source_record=relationship.source_record,
                observed_at=relationship.observed_at,
                confidence=relationship.confidence,
            )
            relationships_ingested += 1
            evidence_ingested += 1
        return GraphIngestResult(
            connector_id=connector.id,
            resources_ingested=resources_ingested,
            relationships_ingested=relationships_ingested,
            evidence_ingested=evidence_ingested,
        )

    async def _upsert_evidence(
        self,
        *,
        connector_id: UUID,
        target_id: UUID,
        resource_id: UUID | None,
        relationship_id: UUID | None,
        subject_type: str,
        reference: str,
        provenance: JsonObject,
        source_record: JsonObject,
        observed_at: object,
        confidence: float,
    ) -> None:
        await self._session.execute(
            text(
                """
                DELETE FROM graph_evidence
                WHERE tenant_id = :tenant_id
                  AND subject_type = :subject_type
                  AND source_reference = :reference
                  AND resource_id IS NOT DISTINCT FROM CAST(:resource_id AS uuid)
                  AND relationship_id IS NOT DISTINCT FROM CAST(:relationship_id AS uuid)
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "subject_type": subject_type,
                "reference": reference,
                "resource_id": resource_id,
                "relationship_id": relationship_id,
            },
        )
        await self._session.execute(
            text(
                """
                INSERT INTO graph_evidence (
                    id, tenant_id, connector_id, target_id, resource_id,
                    relationship_id, subject_type, source_reference, provenance,
                    source_record, observed_at, confidence
                )
                VALUES (
                    :id, :tenant_id, :connector_id, :target_id,
                    CAST(:resource_id AS uuid), CAST(:relationship_id AS uuid),
                    :subject_type, :reference, CAST(:provenance AS jsonb),
                    CAST(:source_record AS jsonb), :observed_at, :confidence
                )
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": self._tenant_id,
                "connector_id": connector_id,
                "target_id": target_id,
                "resource_id": resource_id,
                "relationship_id": relationship_id,
                "subject_type": subject_type,
                "reference": reference,
                "provenance": _json(provenance),
                "source_record": _json(source_record),
                "observed_at": observed_at,
                "confidence": confidence,
            },
        )

    async def list_resources(
        self,
        connector_id: UUID | None,
        resource_class: ResourceClass | None,
    ) -> list[GraphResourceRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT resource.*, COALESCE((
                    SELECT jsonb_agg(row_to_json(evidence)::jsonb)
                    FROM graph_evidence AS evidence
                    WHERE evidence.tenant_id = resource.tenant_id
                      AND evidence.resource_id = resource.id
                ), '[]'::jsonb) AS evidence
                FROM graph_resource AS resource
                WHERE resource.tenant_id = :tenant_id
                  AND (CAST(:connector_id AS uuid) IS NULL
                       OR resource.connector_id = CAST(:connector_id AS uuid))
                  AND (CAST(:resource_class AS text) IS NULL
                       OR resource.resource_class = CAST(:resource_class AS text))
                ORDER BY resource.resource_class, resource.display_name, resource.id
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "connector_id": connector_id,
                "resource_class": resource_class.value if resource_class is not None else None,
            },
        )
        return [
            GraphResourceRecord.model_validate(
                {**dict(row), "evidence": [_evidence(value) for value in row["evidence"]]}
            )
            for row in result.mappings()
        ]

    async def neighbors(
        self,
        resource_id: UUID,
        *,
        max_depth: int,
        minimum_confidence: float,
        statuses: set[RelationStatus],
    ) -> list[GraphNeighbor]:
        status_values = [status.value for status in sorted(statuses)]
        result = await self._session.execute(
            text(
                """
                WITH RECURSIVE walk (
                    current_id, neighbor_id, relationship_id, direction, depth, visited
                ) AS (
                    SELECT
                        CAST(:resource_id AS uuid),
                        CASE
                            WHEN edge.source_resource_id = CAST(:resource_id AS uuid)
                            THEN edge.destination_resource_id
                            ELSE edge.source_resource_id
                        END,
                        edge.id,
                        CASE
                            WHEN edge.source_resource_id = CAST(:resource_id AS uuid)
                            THEN 'outgoing' ELSE 'incoming'
                        END,
                        1,
                        ARRAY[CAST(:resource_id AS uuid),
                            CASE
                                WHEN edge.source_resource_id = CAST(:resource_id AS uuid)
                                THEN edge.destination_resource_id
                                ELSE edge.source_resource_id
                            END]
                    FROM graph_relationship AS edge
                    WHERE edge.tenant_id = :tenant_id
                      AND (edge.source_resource_id = CAST(:resource_id AS uuid)
                           OR edge.destination_resource_id = CAST(:resource_id AS uuid))
                      AND edge.confidence >= :minimum_confidence
                      AND edge.relation_status = ANY(CAST(:statuses AS varchar[]))

                    UNION ALL

                    SELECT
                        walk.neighbor_id,
                        CASE
                            WHEN edge.source_resource_id = walk.neighbor_id
                            THEN edge.destination_resource_id
                            ELSE edge.source_resource_id
                        END,
                        edge.id,
                        CASE
                            WHEN edge.source_resource_id = walk.neighbor_id
                            THEN 'outgoing' ELSE 'incoming'
                        END,
                        walk.depth + 1,
                        walk.visited || CASE
                            WHEN edge.source_resource_id = walk.neighbor_id
                            THEN edge.destination_resource_id
                            ELSE edge.source_resource_id
                        END
                    FROM walk
                    JOIN graph_relationship AS edge
                      ON edge.source_resource_id = walk.neighbor_id
                      OR edge.destination_resource_id = walk.neighbor_id
                    WHERE walk.depth < :max_depth
                      AND edge.tenant_id = :tenant_id
                      AND edge.confidence >= :minimum_confidence
                      AND edge.relation_status = ANY(CAST(:statuses AS varchar[]))
                      AND NOT (
                          CASE
                              WHEN edge.source_resource_id = walk.neighbor_id
                              THEN edge.destination_resource_id
                              ELSE edge.source_resource_id
                          END = ANY(walk.visited)
                      )
                ),
                ranked AS (
                    SELECT *,
                        row_number() OVER (
                            PARTITION BY neighbor_id, relationship_id, direction
                            ORDER BY depth
                        ) AS duplicate_rank
                    FROM walk
                )
                SELECT
                    ranked.neighbor_id,
                    ranked.relationship_id,
                    ranked.direction,
                    ranked.depth,
                    row_to_json(resource)::jsonb AS resource_json,
                    row_to_json(relationship)::jsonb AS relationship_json,
                    COALESCE((
                        SELECT jsonb_agg(row_to_json(evidence)::jsonb)
                        FROM graph_evidence AS evidence
                        WHERE evidence.tenant_id = resource.tenant_id
                          AND evidence.resource_id = resource.id
                    ), '[]'::jsonb) AS resource_evidence,
                    COALESCE((
                        SELECT jsonb_agg(row_to_json(evidence)::jsonb)
                        FROM graph_evidence AS evidence
                        WHERE evidence.tenant_id = relationship.tenant_id
                          AND evidence.relationship_id = relationship.id
                    ), '[]'::jsonb) AS relationship_evidence
                FROM ranked
                JOIN graph_resource AS resource
                  ON resource.tenant_id = :tenant_id
                 AND resource.id = ranked.neighbor_id
                JOIN graph_relationship AS relationship
                  ON relationship.tenant_id = :tenant_id
                 AND relationship.id = ranked.relationship_id
                WHERE ranked.duplicate_rank = 1
                ORDER BY ranked.depth, resource.resource_class, resource.display_name
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "resource_id": resource_id,
                "max_depth": max_depth,
                "minimum_confidence": minimum_confidence,
                "statuses": status_values,
            },
        )
        return [
            GraphNeighbor(
                resource=GraphResourceRecord.model_validate(
                    {
                        **row["resource_json"],
                        "evidence": [_evidence(item) for item in row["resource_evidence"]],
                    }
                ),
                relationship=GraphRelationshipRecord.model_validate(
                    {
                        **row["relationship_json"],
                        "evidence": [_evidence(item) for item in row["relationship_evidence"]],
                    }
                ),
                direction=str(row["direction"]),
                depth=int(row["depth"]),
            )
            for row in result.mappings()
        ]


def _evidence(value: object) -> GraphEvidence:
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict):
        raise TypeError("graph evidence must be an object")
    return GraphEvidence.model_validate(value)
