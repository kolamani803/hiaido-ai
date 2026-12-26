import hashlib
import json
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from enterprise_ai_ops.agents.contracts import (
    AgentBuildRequest,
    AgentCapability,
    AgentCapabilityRecord,
    AgentCardPublishRequest,
    AgentCardRecord,
    AgentDefinition,
    AgentDelegationRecord,
    AgentDelegationRequest,
    AgentEvaluationRecord,
    AgentExecuteRequest,
    AgentExecutionEvidence,
    AgentExecutionResult,
    AgentRecord,
    AgentScope,
    AgentSuspendRequest,
)
from enterprise_ai_ops.agents.execution import CapabilityExecutor
from enterprise_ai_ops.agents.policy import A2ADelegationFacts, allows_a2a_delegation
from enterprise_ai_ops.agents.repository import AgentRepository
from enterprise_ai_ops.connectors.contracts import JsonObject, Operation, VerificationStatus


class AgentPolicyError(ValueError):
    pass


class AgentNotFoundError(LookupError):
    pass


class AgentService:
    def __init__(
        self,
        repository: AgentRepository,
        executor: CapabilityExecutor,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._repository = repository
        self._executor = executor
        self._clock = clock or (lambda: datetime.now(UTC))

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
                    target_auth_revision=capability.resolved_target_auth_revision,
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
            if (
                capability.resolved_target_id is None
                or capability.resolved_target_auth_revision is None
                or capability.resolved_target_auth_revision <= 0
            ):
                raise AgentPolicyError(
                    "agent capabilities must resolve to one onboarded execution target"
                )
        return capabilities

    async def list(self) -> list[AgentRecord]:
        return await self._repository.list()

    async def list_cards(self) -> Sequence[AgentCardRecord]:
        return await self._repository.list_cards()

    async def publish_card(
        self,
        agent_id: UUID,
        request: AgentCardPublishRequest,
        published_by: str,
    ) -> AgentCardRecord:
        agent = await self._repository.get_active(agent_id)
        if agent is None:
            raise AgentNotFoundError("agent was not found")
        self._validate_agent_card_scope(agent)
        now = self._clock()
        card_document: JsonObject = {
            "schema_version": 1,
            "agent_id": str(agent.id),
            "name": agent.name,
            "definition_id": str(agent.definition_id),
            "definition_version": agent.definition_version,
            "definition_hash": agent.definition_hash,
            "read_only": agent.definition.read_only,
            "simulation": agent.definition.scope.simulation,
            "tenant_id": str(agent.tenant_id),
            "scope": agent.definition.scope.model_dump(mode="json"),
            "capabilities": [
                capability.model_dump(mode="json")
                for capabilities in agent.definition.capabilities_by_domain.values()
                for capability in capabilities
            ],
        }
        card = AgentCardRecord(
            id=uuid4(),
            tenant_id=agent.tenant_id,
            agent_id=agent.id,
            definition_id=agent.definition_id,
            definition_version=agent.definition_version,
            card=card_document,
            card_hash=_hash(card_document),
            status="draft",
            published_by=published_by,
            published_at=now,
            expires_at=now + timedelta(seconds=request.expires_in_seconds),
        )
        return await self._repository.create_card(card)

    async def evaluate_card(
        self,
        card_id: UUID,
        evaluated_by: str,
    ) -> AgentEvaluationRecord:
        card = await self._repository.get_card(card_id)
        if card is None:
            raise AgentNotFoundError("agent card was not found")
        now = self._clock()
        if card.expires_at <= now or card.status != "draft":
            raise AgentPolicyError("only an unexpired draft card can be evaluated")
        agent = await self._repository.get_active(card.agent_id)
        checks: JsonObject = {
            "agent_active": agent is not None,
            "definition_current": (agent is not None and agent.definition_id == card.definition_id),
            "hash_valid": _hash(card.card) == card.card_hash,
            "simulation_only": (agent is not None and agent.definition.scope.simulation),
            "read_only": agent is not None and agent.definition.read_only,
            "target_bindings": self._card_has_exact_target_bindings(agent),
        }
        passed = all(value is True for value in checks.values())
        evaluation = AgentEvaluationRecord(
            id=uuid4(),
            tenant_id=card.tenant_id,
            agent_id=card.agent_id,
            definition_id=card.definition_id,
            card_id=card.id,
            passed=passed,
            checks=checks,
            threshold=1.0,
            evaluated_by=evaluated_by,
            evaluated_at=now,
        )
        saved = await self._repository.create_evaluation(evaluation)
        await self._repository.set_card_status(card.id, "active" if passed else "rejected")
        return saved

    async def delegate(
        self,
        request: AgentDelegationRequest,
        *,
        requester_issuer: str,
        requester_subject: str,
    ) -> AgentDelegationRecord:
        existing = await self._repository.existing_delegation(request.idempotency_key)
        if existing is not None:
            if (
                existing.requester_issuer != requester_issuer
                or existing.requester_subject != requester_subject
                or existing.request != request.model_dump(mode="json")
            ):
                raise AgentPolicyError("delegation idempotency key has conflicting reuse")
            return existing
        card = await self._repository.get_card(request.card_id)
        if card is None:
            raise AgentNotFoundError("agent card was not found")
        now = self._clock()
        unexpired = card.expires_at > now
        if card.status != "active" or not unexpired:
            raise AgentPolicyError("agent card is unavailable or expired")
        evaluation = await self._repository.passing_evaluation_for_card(card.id)
        if evaluation is None:
            raise AgentPolicyError("agent card has not passed evaluation")
        agent = await self._repository.get_active(card.agent_id)
        if agent is None or agent.definition_id != card.definition_id:
            raise AgentPolicyError("agent definition changed or the agent was suspended")
        current = await self._repository.list_current_capabilities([request.capability_id])
        capability = next(
            (item for item in current if item.id == request.capability_id),
            None,
        )
        target_current = (
            capability is not None
            and capability.resolved_target_id == request.target_id
            and capability.resolved_target_auth_revision is not None
            and capability.resolved_target_auth_revision > 0
        )
        capability_in_scope = request.capability_id in agent.definition.capability_ids
        target_in_scope = request.target_id in agent.definition.scope.target_ids
        stored_capability = next(
            (
                item
                for values in agent.definition.capabilities_by_domain.values()
                for item in values
                if item.id == request.capability_id
            ),
            None,
        )
        capability_target_match = (
            stored_capability is not None
            and stored_capability.target_id == request.target_id
            and capability is not None
            and stored_capability.target_auth_revision == capability.resolved_target_auth_revision
        )
        facts = A2ADelegationFacts(
            card_active=card.status == "active",
            evaluation_passed=evaluation.passed,
            definition_current=agent.definition_id == card.definition_id,
            target_current=target_current,
            same_tenant=card.tenant_id == agent.tenant_id,
            agent_active=agent.active,
            simulation_only=agent.definition.scope.simulation,
            read_only=agent.definition.read_only,
            capability_in_scope=capability_in_scope,
            target_in_scope=target_in_scope,
            capability_target_match=capability_target_match,
            unexpired=unexpired,
        )
        if not allows_a2a_delegation(facts):
            raise AgentPolicyError("delegation policy denied the requested scope or drift")
        self._validate_delegation_request(agent, request)
        result = await self.execute(
            agent.id,
            AgentExecuteRequest(
                capability_id=request.capability_id,
                target_id=request.target_id,
                input=request.input,
            ),
            tenant_id=str(agent.tenant_id),
        )
        completed_at = self._clock()
        delegation = AgentDelegationRecord(
            id=uuid4(),
            tenant_id=agent.tenant_id,
            card_id=card.id,
            agent_id=agent.id,
            definition_id=agent.definition_id,
            requester_issuer=requester_issuer,
            requester_subject=requester_subject,
            capability_id=request.capability_id,
            target_id=request.target_id,
            idempotency_key=request.idempotency_key,
            status="completed",
            request=request.model_dump(mode="json"),
            result=result.model_dump(mode="json"),
            failure=None,
            created_at=now,
            expires_at=now + timedelta(seconds=request.expires_in_seconds),
            completed_at=completed_at,
        )
        return await self._repository.create_delegation(delegation)

    async def suspend(
        self,
        agent_id: UUID,
        request: AgentSuspendRequest,
        *,
        actor_issuer: str,
        actor_subject: str,
    ) -> AgentRecord:
        try:
            return await self._repository.suspend_agent(
                agent_id,
                actor_issuer=actor_issuer,
                actor_subject=actor_subject,
                reason=request.reason,
            )
        except LookupError as exc:
            raise AgentNotFoundError("agent was not found") from exc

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
                target_auth_revision=capability.resolved_target_auth_revision,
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

    @staticmethod
    def _validate_agent_card_scope(agent: AgentRecord) -> None:
        if not agent.active or not agent.definition.read_only:
            raise AgentPolicyError("only active read-only agents can be published")
        if not agent.definition.scope.simulation:
            raise AgentPolicyError("only simulation agents can be published")
        if not agent.definition.capability_ids or not agent.definition.scope.target_ids:
            raise AgentPolicyError("agent card requires exact capability and target scope")

    @staticmethod
    def _card_has_exact_target_bindings(agent: AgentRecord | None) -> bool:
        if agent is None:
            return False
        capabilities = [
            capability
            for values in agent.definition.capabilities_by_domain.values()
            for capability in values
        ]
        return bool(capabilities) and all(
            capability.operation is Operation.READ
            and capability.target_id is not None
            and capability.target_id in agent.definition.scope.target_ids
            and capability.target_auth_revision is not None
            and capability.target_auth_revision > 0
            for capability in capabilities
        )

    @staticmethod
    def _validate_delegation_request(
        agent: AgentRecord,
        request: AgentDelegationRequest,
    ) -> None:
        if request.capability_id not in agent.definition.capability_ids:
            raise AgentPolicyError("delegated capability is outside the agent card scope")
        if request.target_id not in agent.definition.scope.target_ids:
            raise AgentPolicyError("delegated target is outside the agent card scope")
        capability = next(
            (
                item
                for values in agent.definition.capabilities_by_domain.values()
                for item in values
                if item.id == request.capability_id
            ),
            None,
        )
        if capability is None or capability.target_id != request.target_id:
            raise AgentPolicyError("delegated capability is not bound to the requested target")


def _hash(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
