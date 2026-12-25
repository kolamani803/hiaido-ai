from collections.abc import Mapping
from uuid import UUID

from enterprise_ai_ops.connectors.repository import ConnectorRepository
from enterprise_ai_ops.connectors.service import ConnectorNotFoundError
from enterprise_ai_ops.graph.adapters import GraphDiscoveryAdapter
from enterprise_ai_ops.graph.contracts import (
    GraphIngestResult,
    GraphNeighbor,
    GraphNeighborResponse,
    GraphResourceRecord,
    RelationStatus,
    ResourceClass,
)
from enterprise_ai_ops.graph.repository import GraphRepository

MAX_GRAPH_DEPTH = 5


class GraphNotFoundError(LookupError):
    pass


class GraphService:
    def __init__(
        self,
        repository: GraphRepository,
        connector_repository: ConnectorRepository,
        adapters: Mapping[str, GraphDiscoveryAdapter],
    ) -> None:
        self._repository = repository
        self._connector_repository = connector_repository
        self._adapters = adapters

    async def ingest(self, connector_id: UUID) -> GraphIngestResult:
        connector = await self._connector_repository.get_connector(connector_id)
        if connector is None:
            raise ConnectorNotFoundError("connector was not found")
        if connector.status.value != "active":
            raise ValueError("connector is not active")
        adapter = self._adapters.get(connector.adapter_key)
        if adapter is None:
            raise ValueError("graph adapter is not registered")
        discovery = await adapter.discover_graph(connector)
        return await self._repository.ingest(connector, discovery)

    async def resources(
        self,
        connector_id: UUID | None,
        resource_class: ResourceClass | None,
    ) -> list[GraphResourceRecord]:
        return await self._repository.list_resources(connector_id, resource_class)

    async def neighbors(
        self,
        resource_id: UUID,
        *,
        depth: int,
        minimum_confidence: float,
        statuses: set[RelationStatus],
    ) -> GraphNeighborResponse:
        if depth < 1 or depth > MAX_GRAPH_DEPTH:
            raise ValueError(f"depth must be between 1 and {MAX_GRAPH_DEPTH}")
        if minimum_confidence < 0 or minimum_confidence > 1:
            raise ValueError("minimum confidence must be between 0 and 1")
        if not statuses:
            raise ValueError("at least one relation status is required")
        neighbors: list[GraphNeighbor] = await self._repository.neighbors(
            resource_id,
            max_depth=depth,
            minimum_confidence=minimum_confidence,
            statuses=statuses,
        )
        if not neighbors:
            resources = await self._repository.list_resources(None, None)
            if all(resource.id != resource_id for resource in resources):
                raise GraphNotFoundError("graph resource was not found")
        return GraphNeighborResponse(
            resource_id=resource_id,
            depth=depth,
            neighbors=neighbors,
        )
