import hashlib
import json
from collections import defaultdict
from uuid import UUID

from enterprise_ai_ops.agents.contracts import (
    AgentBuildRequest,
    AgentCapability,
    AgentCapabilityRecord,
    AgentDefinition,
    AgentExecuteRequest,
    AgentExecutionEvidence,
    AgentExecutionResult,
    AgentRecord,
    AgentScope,
)
from enterprise_ai_ops.agents.execution import CapabilityExecutor
from enterprise_ai_ops.agents.repository import AgentRepository
from enterprise_ai_ops.connectors.contracts import JsonObject, Operation, VerificationStatus


class AgentPolicyError(ValueError):
    pass


class AgentNotFoundError(LookupError):
    pass


class AgentService:
    def __init__(self, repository: AgentRepository, executor: CapabilityExecutor) -> None:
        self._repository = repository
        self._executor = executor

    async def build(
        self,
        request: AgentBuildRequest,
        created_by: str,
        *,
        tenant_id: str,
    ) -> AgentRecord:
        capabilities = await self._repository.list_current_capabilities(request.capability_ids)
        if request.capability_ids is not None:
            requested = set(request.capability_ids)
            returned = {capability.id for capability in capabilities}
            if requested != returned:
                raise AgentPolicyError(
                    "capability is not current or does not belong to this tenant"
                )
            eligible = self._validate_eligible(capabilities)
        else:
            candidates = [
                capability
                for capability in capabilities
                if capability.operation is Operation.READ
                and capability.enabled
                and capability.verification_status is VerificationStatus.APPROVED
            ]
            if not candidates:
                raise AgentPolicyError("no approved, enabled read capabilities are available")
            eligible = self._validate_eligible(candidates)
        grouped: dict[str, list[AgentCapability]] = defaultdict(list)
        for capability in eligible:
            grouped[capability.domain].append(
                AgentCapability(
                    id=capability.id,
                    connector_id=capability.connector_id,
                    manifest_id=capability.manifest_id,
                    manifest_version=capability.manifest_version,
                    domain=capability.domain,
                    semantic_class=capability.semantic_class,
                    operation=capability.operation,
                    output_schema=capability.output_schema,
                    target_selector=capability.target_selector_metadata,
                    target_id=capability.resolved_target_id,
                )
            )
        for values in grouped.values():
            values.sort(key=lambda value: (value.semantic_class, str(value.id)))
        ordered = sorted(eligible, key=lambda value: str(value.id))
        connector_ids = sorted({capability.connector_id for capability in ordered})
        target_keys = sorted(
            {
                str(capability.target_selector_metadata["target_key"])
                for capability in ordered
                if isinstance(capability.target_selector_metadata.get("target_key"), str)
            }
        )
        definition = AgentDefinition(
            name=request.name,
            description=request.description,
            capability_ids=[capability.id for capability in ordered],
            capabilities_by_domain=dict(sorted(grouped.items())),
            scope=AgentScope(
                tenant_id=UUID(tenant_id),
                domains=sorted(grouped),
                connector_ids=connector_ids,
                target_keys=target_keys,
                target_ids=sorted(
                    {
                        capability.resolved_target_id
                        for capability in ordered
                        if capability.resolved_target_id is not None
                    }
                ),
                simulation=all(capability.connector_simulation for capability in ordered),
            ),
            created_by=created_by,
        )
        definition_json = definition.model_dump(mode="json")
        definition_json = json.loads(json.dumps(definition_json, sort_keys=True))
        digest = hashlib.sha256(
            json.dumps(
                definition_json,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("utf-8")
        ).hexdigest()
        return await self._repository.create_definition(
            request.name,
            definition_json,
            digest,
            definition.capability_ids,
            created_by,
        )

    @staticmethod
    def _validate_eligible(
        capabilities: list[AgentCapabilityRecord],
    ) -> list[AgentCapabilityRecord]:
        if not capabilities:
            raise AgentPolicyError("at least one capability is required")
        for capability in capabilities:
            if capability.operation is not Operation.READ:
                raise AgentPolicyError("write capabilities cannot be attached to an agent")
            if not capability.enabled:
                raise AgentPolicyError("agent capabilities must be enabled")
            if capability.verification_status is not VerificationStatus.APPROVED:
                raise AgentPolicyError("agent capabilities must be approved")
            if capability.resolved_target_id is None:
                raise AgentPolicyError(
                    "agent capabilities must resolve to one onboarded execution target"
                )
        return capabilities

    async def list(self) -> list[AgentRecord]:
        return await self._repository.list()

    async def execute(
        self,
        agent_id: UUID,
        request: AgentExecuteRequest,
        *,
        tenant_id: str,
    ) -> AgentExecutionResult:
        agent = await self._repository.get_active(agent_id)
        if agent is None:
            raise AgentNotFoundError("agent was not found")
        if not agent.definition.scope.simulation:
            raise AgentPolicyError("deterministic M1 execution requires a simulation scope")
        capability_ids = agent.definition.capability_ids
        if request.capability_id is not None and request.capability_id not in capability_ids:
            raise AgentPolicyError("capability is not allowed by this agent")
        if (
            request.target_id is not None
            and request.target_id not in agent.definition.scope.target_ids
        ):
            raise AgentPolicyError("target is not allowed by this agent")
        if request.target_id is None and len(agent.definition.scope.target_ids) > 1:
            raise AgentPolicyError("an exact target_id is required for this agent")
        current = await self._repository.list_current_capabilities(capability_ids)
        eligible = self._validate_eligible(current)
        if {capability.id for capability in eligible} != set(capability_ids):
            raise AgentPolicyError("agent definition is stale")
        stored = {
            capability.id: capability
            for capabilities in agent.definition.capabilities_by_domain.values()
            for capability in capabilities
        }
        for capability in eligible:
            expected = stored.get(capability.id)
            if expected is None:
                raise AgentPolicyError("agent capability binding is stale")
            actual_binding = AgentCapability(
                id=capability.id,
                connector_id=capability.connector_id,
                manifest_id=capability.manifest_id,
                manifest_version=capability.manifest_version,
                domain=capability.domain,
                semantic_class=capability.semantic_class,
                operation=capability.operation,
                output_schema=capability.output_schema,
                target_selector=capability.target_selector_metadata,
                target_id=capability.resolved_target_id,
            )
            if actual_binding.binding_key() != expected.binding_key():
                raise AgentPolicyError("agent capability binding is stale")
        selected_capability = next(
            (
                value
                for value in sorted(
                    eligible,
                    key=lambda value: (value.domain, value.semantic_class, str(value.id)),
                )
                if (request.capability_id is None or value.id == request.capability_id)
                and (request.target_id is None or value.resolved_target_id == request.target_id)
            ),
            None,
        )
        if selected_capability is None:
            raise AgentNotFoundError("allowed capability was not found")
        data = await self._executor.execute(selected_capability, request.input)
        provenance: JsonObject = {
            "tenant_id": tenant_id,
            "simulation": agent.definition.scope.simulation,
            "execution": "deterministic_stub",
            "model_call": False,
            "connector_id": str(selected_capability.connector_id),
            "manifest_id": str(selected_capability.manifest_id),
        }
        evidence = AgentExecutionEvidence(
            capability_id=selected_capability.id,
            connector_id=selected_capability.connector_id,
            manifest_id=selected_capability.manifest_id,
            manifest_version=selected_capability.manifest_version,
            domain=selected_capability.domain,
            semantic_class=selected_capability.semantic_class,
            operation=selected_capability.operation,
            data=data,
            provenance=provenance,
        )
        return AgentExecutionResult(
            agent_id=agent.id,
            definition_id=agent.definition_id,
            evidence=evidence,
        )
