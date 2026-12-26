from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from enterprise_ai_ops.agents.contracts import AgentExecuteRequest, AgentRecord
from enterprise_ai_ops.agents.service import AgentService
from enterprise_ai_ops.connectors.contracts import JsonObject, JsonValue
from enterprise_ai_ops.graph.contracts import RelationStatus
from enterprise_ai_ops.graph.service import GraphNotFoundError, GraphService
from enterprise_ai_ops.investigations.contracts import (
    EvidenceReference,
    EvidenceStatus,
    FindingKind,
    InvestigationChecks,
    InvestigationCreate,
    InvestigationFinding,
    InvestigationPlan,
    InvestigationPlanTask,
    InvestigationRecord,
    InvestigationStatus,
    InvestigationTaskStatus,
)
from enterprise_ai_ops.investigations.repository import InvestigationRepository
from enterprise_ai_ops.investigations.scenarios import ScenarioRegistry


class InvestigationNotFoundError(LookupError):
    pass


class InvestigationPolicyError(ValueError):
    pass


class InvestigationService:
    def __init__(
        self,
        repository: InvestigationRepository,
        graph_service: GraphService,
        agent_service: AgentService,
        scenarios: ScenarioRegistry | None = None,
    ) -> None:
        self._repository = repository
        self._graph = graph_service
        self._agents = agent_service
        self._scenarios = scenarios or ScenarioRegistry()

    async def create(
        self,
        request: InvestigationCreate,
        *,
        tenant_id: str,
        requester_issuer: str,
        requester_subject: str,
    ) -> InvestigationRecord:
        resources = await self._graph.resources(request.connector_id, None)
        resource = self._select_resource(request, resources)
        try:
            scenario = self._scenarios.resolve(resource.resource_key, request.query)
        except LookupError as exc:
            raise InvestigationPolicyError(str(exc)) from exc
        agents = await self._agents.list()
        agent = self._select_agent(agents, request.connector_id, resource.target_id)
        capabilities = sorted(
            agent.definition.capabilities_by_domain.values(),
            key=lambda items: str(items[0].id) if items else "",
        )
        flattened = sorted(
            (capability for domain in capabilities for capability in domain),
            key=lambda item: (item.domain, item.semantic_class, str(item.id)),
        )
        if len(flattened) < scenario.minimum_tasks:
            raise InvestigationPolicyError(
                f"at least {scenario.minimum_tasks} governed evidence sources are required"
            )
        plan_tasks = [
            InvestigationPlanTask(
                task_type="agent_read",
                domain=capability.domain,
                capability_id=capability.id,
                description=(
                    f"Collect deterministic evidence from {capability.semantic_class} "
                    f"through the selected governed agent."
                ),
            )
            for capability in flattened
        ]
        plan_tasks.append(
            InvestigationPlanTask(
                task_type="graph_neighbors",
                domain="topology",
                description="Read graph neighbors and provenance for service impact context.",
            )
        )
        plan = InvestigationPlan(
            strategy="single-governed-agent-evidence-enumeration",
            scenario_key=scenario.key,
            selected_agent_id=agent.id,
            selected_definition_id=agent.definition_id,
            tasks=plan_tasks,
        )
        record = await self._repository.create(
            request,
            resource_id=resource.id,
            agent_id=agent.id,
            agent_definition_id=agent.definition_id,
            requester_issuer=requester_issuer,
            requester_subject=requester_subject,
            plan=plan,
        )

        refs: list[EvidenceReference] = []
        findings: list[InvestigationFinding] = []
        checked = ["simulation_connector", "governed_agent", "active_definition", "graph_resource"]
        unavailable: list[str] = []
        conflicts: list[str] = []
        metric_values: list[float] = []

        for capability in flattened:
            try:
                result = await self._agents.execute(
                    agent.id,
                    AgentExecuteRequest(
                        capability_id=capability.id,
                        target_id=resource.target_id,
                        input={"resource_key": resource.resource_key},
                    ),
                    tenant_id=tenant_id,
                )
                reference = EvidenceReference(
                    id=f"agent:{capability.id}",
                    source=f"{capability.domain}/{capability.semantic_class}",
                    reference=f"agent-execution://{agent.id}/{capability.id}",
                    status=EvidenceStatus.CHECKED,
                    simulation=True,
                    data=result.evidence.data,
                )
                refs.append(reference)
                task = await self._repository.add_task(
                    record.id,
                    task_type="agent_read",
                    domain=capability.domain,
                    capability_id=capability.id,
                    status=InvestigationTaskStatus.COMPLETED.value,
                    evidence_refs=[reference.id],
                    evidence=result.evidence.model_dump(mode="json"),
                    error=None,
                )
                reference.task_id = task.id
                checked.append(f"capability:{capability.semantic_class}")
                if capability.semantic_class == scenario.metric_semantic_class:
                    metric_values.extend(
                        _numbers_at_key(result.evidence.data, scenario.metric_field)
                    )
            except (LookupError, PermissionError, ValueError, TypeError) as exc:
                source = f"{capability.domain}/{capability.semantic_class}"
                unavailable.append(source)
                await self._repository.add_task(
                    record.id,
                    task_type="agent_read",
                    domain=capability.domain,
                    capability_id=capability.id,
                    status=InvestigationTaskStatus.UNAVAILABLE.value,
                    evidence_refs=[],
                    evidence={},
                    error=str(exc),
                )

        try:
            neighbors = await self._graph.neighbors(
                resource.id,
                depth=3,
                minimum_confidence=0.7,
                statuses={RelationStatus.CONFIRMED, RelationStatus.INFERRED},
            )
            graph_data: JsonObject = {
                "neighbor_count": len(neighbors.neighbors),
                "neighbors": [
                    {
                        "resource_key": neighbor.resource.resource_key,
                        "depth": neighbor.depth,
                        "relation": neighbor.relationship.relation_type.value,
                        "status": neighbor.relationship.relation_status.value,
                    }
                    for neighbor in neighbors.neighbors
                ],
            }
            graph_reference = EvidenceReference(
                id=f"graph:{resource.id}",
                source="topology",
                reference=f"graph-resource://{resource.id}",
                status=EvidenceStatus.CHECKED,
                simulation=True,
                data=graph_data,
            )
            refs.append(graph_reference)
            graph_task = await self._repository.add_task(
                record.id,
                task_type="graph_neighbors",
                domain="topology",
                capability_id=None,
                status=InvestigationTaskStatus.COMPLETED.value,
                evidence_refs=[graph_reference.id],
                evidence=graph_data,
                error=None,
            )
            graph_reference.task_id = graph_task.id
            checked.append("graph_neighbors")
        except (GraphNotFoundError, LookupError, ValueError, TypeError) as exc:
            unavailable.append("graph_neighbors")
            await self._repository.add_task(
                record.id,
                task_type="graph_neighbors",
                domain="topology",
                capability_id=None,
                status=InvestigationTaskStatus.UNAVAILABLE.value,
                evidence_refs=[],
                evidence={},
                error=str(exc),
            )

        if metric_values:
            if len(set(metric_values)) > 1:
                conflicts.append(f"{scenario.metric_field}:multiple_values")
            metric = max(metric_values)
            triggered = _compare(metric, scenario.comparison, scenario.threshold)
            metric_ref = next(
                ref for ref in refs if ref.source.endswith(scenario.metric_semantic_class)
            )
            graph_refs = [ref.id for ref in refs if ref.source == "topology"]
            findings.extend(
                [
                    InvestigationFinding(
                        kind=FindingKind.OBSERVATION,
                        statement=(
                            f"{scenario.metric_field} is {metric:g}; the configured "
                            f"scenario threshold is {scenario.threshold:g}."
                        ),
                        confidence=1.0,
                        evidence_refs=[metric_ref.id, *graph_refs],
                    ),
                    InvestigationFinding(
                        kind=FindingKind.HYPOTHESIS,
                        statement=(
                            "The selected service is degraded because its observed compute "
                            "signal exceeds the configured saturation threshold."
                            if triggered
                            else "The current synthetic evidence does not establish saturation."
                        ),
                        confidence=0.93 if triggered and not conflicts else 0.65,
                        evidence_refs=[metric_ref.id],
                    ),
                    InvestigationFinding(
                        kind=FindingKind.RECOMMENDATION,
                        statement=(
                            f"Propose the bounded simulation action "
                            f"{scenario.action_operation} with exact parameters "
                            f"{scenario.action_parameters}."
                            if triggered
                            else "Do not propose remediation while the scenario threshold is unmet."
                        ),
                        confidence=0.92 if triggered else 0.99,
                        evidence_refs=[metric_ref.id],
                    ),
                ]
            )
        confidence = 0.95 if metric_values and not unavailable and not conflicts else 0.6
        reason = (
            "One active governed simulation agent, deterministic metric evidence, and graph "
            "provenance agree without model-generated claims."
            if confidence >= 0.9
            else "Some evidence sources are unavailable or conflict; findings require review."
        )
        return await self._repository.complete(
            record.id,
            evidence_refs=refs,
            findings=findings,
            confidence=confidence,
            confidence_reason=reason,
            checks=InvestigationChecks(
                checked=sorted(set(checked)),
                unavailable=sorted(set(unavailable)),
                conflicts=sorted(set(conflicts)),
            ),
            status=(InvestigationStatus.COMPLETED if metric_values else InvestigationStatus.FAILED),
        )

    async def get(self, investigation_id: UUID) -> InvestigationRecord:
        record = await self._repository.get(investigation_id)
        if record is None:
            raise InvestigationNotFoundError("investigation was not found")
        return record

    async def list(self) -> list[InvestigationRecord]:
        return await self._repository.list()

    @staticmethod
    def _select_resource(
        request: InvestigationCreate,
        resources: Sequence[Any],
    ) -> Any:
        selected = [
            resource
            for resource in resources
            if (request.target_id is None or resource.target_id == request.target_id)
            and (
                (request.resource_id is not None and resource.id == request.resource_id)
                or (
                    request.query is not None
                    and (
                        str(request.query).lower() in resource.resource_key.lower()
                        or str(request.query).lower() in resource.display_name.lower()
                    )
                )
            )
        ]
        if not selected and request.query is not None:
            selected = [
                resource
                for resource in resources
                if request.target_id is None or resource.target_id == request.target_id
            ]
        if len(selected) == 0:
            raise InvestigationNotFoundError("investigation resource was not found")
        if request.resource_id is None:
            selected.sort(
                key=lambda resource: (
                    0 if resource.resource_class.value == "business_service" else 1,
                    resource.resource_key,
                    str(resource.id),
                )
            )
            best_class = selected[0].resource_class
            best = [resource for resource in selected if resource.resource_class == best_class]
            if request.target_id is None and len({resource.target_id for resource in best}) > 1:
                raise InvestigationPolicyError(
                    "multiple eligible targets require an explicit target_id"
                )
        return selected[0]

    @staticmethod
    def _select_agent(
        agents: Sequence[AgentRecord],
        connector_id: UUID,
        target_id: UUID,
    ) -> AgentRecord:
        eligible = [
            agent
            for agent in agents
            if agent.active
            and agent.definition.read_only
            and agent.definition.scope.simulation
            and connector_id in agent.definition.scope.connector_ids
            and target_id in agent.definition.scope.target_ids
        ]
        if not eligible:
            raise InvestigationPolicyError("no active governed simulation agent is available")
        eligible.sort(key=lambda agent: (agent.name, str(agent.id)))
        return eligible[0]


def _numbers_at_key(value: JsonValue | Mapping[str, JsonValue], key: str) -> list[float]:
    found: list[float] = []
    if isinstance(value, Mapping):
        for nested_key, nested in value.items():
            if (
                nested_key == key
                and isinstance(nested, (int, float))
                and not isinstance(nested, bool)
            ):
                found.append(float(nested))
            elif isinstance(nested, (dict, list)):
                found.extend(_numbers_at_key(nested, key))
    elif isinstance(value, list):
        for nested in value:
            if isinstance(nested, (dict, list)):
                found.extend(_numbers_at_key(nested, key))
    return found


def _compare(actual: float, operator: str, expected: float) -> bool:
    if operator == "greater_than_or_equal":
        return actual >= expected
    if operator == "less_than_or_equal":
        return actual <= expected
    if operator == "greater_than":
        return actual > expected
    if operator == "less_than":
        return actual < expected
    if operator == "equal":
        return actual == expected
    raise ValueError(f"unsupported deterministic comparison {operator!r}")
