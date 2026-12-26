import hashlib
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from enterprise_ai_ops.connectors.contracts import ConnectorRecord
from enterprise_ai_ops.investigations.contracts import (
    FindingKind,
    InvestigationRecord,
    InvestigationStatus,
    ScenarioDefinition,
)
from enterprise_ai_ops.investigations.repository import InvestigationRepository
from enterprise_ai_ops.investigations.scenarios import ScenarioRegistry
from enterprise_ai_ops.workflows.adapters import SimulationRemediationAdapter
from enterprise_ai_ops.workflows.contracts import (
    ActionProposalCreate,
    ActionProposalResponse,
    ApprovalBinding,
    ApprovalDecision,
    ApprovalDecisionResponse,
    ApprovalRequestRecord,
    ApprovalStatus,
    RemediationProposalRecord,
    WorkflowRunRecord,
    WorkflowStatus,
)
from enterprise_ai_ops.workflows.repository import WorkflowRepository
from enterprise_ai_ops.workflows.verifier import IndependentSimulationVerifier

POLICY_VERSION = "m1-simulation-policy-v1"
APPROVAL_LIFETIME = timedelta(minutes=15)


class WorkflowNotFoundError(LookupError):
    pass


class WorkflowPolicyError(ValueError):
    pass


class WorkflowService:
    def __init__(
        self,
        repository: WorkflowRepository,
        investigation_repository: InvestigationRepository,
        adapters: Mapping[str, SimulationRemediationAdapter],
        scenarios: ScenarioRegistry | None = None,
        verifier: IndependentSimulationVerifier | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._repository = repository
        self._investigations = investigation_repository
        self._adapters = adapters
        self._scenarios = scenarios or ScenarioRegistry()
        self._verifier = verifier or IndependentSimulationVerifier()
        self._clock = clock or (lambda: datetime.now(UTC))

    async def propose(
        self,
        request: ActionProposalCreate,
        *,
        requester_issuer: str,
        requester_subject: str,
    ) -> ActionProposalResponse:
        investigation = await self._investigations.get(request.investigation_id)
        if investigation is None:
            raise WorkflowNotFoundError("investigation was not found")
        self._validate_investigation(investigation)
        scenario = self._scenarios.get(investigation.scenario_key)
        context = await self._repository.action_context(
            investigation.id,
            operation=scenario.action_operation,
            semantic_class=scenario.action_semantic_class,
        )
        if context is None:
            raise WorkflowPolicyError("the exact simulation action is not currently discovered")
        self._validate_context(context, investigation, scenario)
        connector = _connector(context)
        adapter = self._adapters.get(connector.adapter_key)
        if adapter is None or adapter.simulation_only is not True:
            raise WorkflowPolicyError("only a simulation-only adapter is permitted")
        if not connector.simulation or adapter.operation != scenario.action_operation:
            raise WorkflowPolicyError("live connector execution is not permitted")
        now = self._clock()
        expiry = now + APPROVAL_LIFETIME
        proposal_source = {
            "tenant_id": str(investigation.tenant_id),
            "requester_issuer": requester_issuer,
            "requester_subject": requester_subject,
            "investigation_id": str(investigation.id),
            "agent_id": str(investigation.agent_id),
            "agent_definition_id": str(investigation.agent_definition_id),
            "connector_id": str(context["connector_id"]),
            "target_id": str(context["target_id"]),
            "target_auth_revision": int(str(context["target_auth_revision"])),
            "resource_id": str(context["graph_resource_id"]),
            "operation": scenario.action_operation,
            "parameters": scenario.action_parameters,
            "environment": connector.environment,
            "policy_version": POLICY_VERSION,
        }
        proposal_hash = _hash(proposal_source)
        existing = await self._repository.existing_proposal(proposal_hash)
        if existing is not None:
            return existing
        proposal_id = uuid4()
        approval_id = uuid4()
        workflow_id = uuid4()
        binding = ApprovalBinding(
            proposal_id=proposal_id,
            tenant_id=investigation.tenant_id,
            requester_issuer=requester_issuer,
            requester_subject=requester_subject,
            agent_id=investigation.agent_id,
            agent_definition_id=investigation.agent_definition_id,
            connector_id=connector.id,
            target_id=UUID(str(context["target_id"])),
            target_key=str(context["target_key"]),
            target_auth_revision=int(str(context["target_auth_revision"])),
            environment=connector.environment,
            operation=scenario.action_operation,
            parameters=scenario.action_parameters,
            policy_version=POLICY_VERSION,
            expires_at=expiry,
            preconditions=scenario.preconditions,
            postconditions=scenario.postconditions,
        )
        approval_hash = _hash(binding.model_dump(mode="json"))
        proposal = RemediationProposalRecord(
            id=proposal_id,
            tenant_id=investigation.tenant_id,
            investigation_id=investigation.id,
            agent_id=investigation.agent_id,
            agent_definition_id=investigation.agent_definition_id,
            connector_id=connector.id,
            target_id=binding.target_id,
            target_key=binding.target_key,
            target_auth_revision=binding.target_auth_revision,
            resource_id=UUID(str(context["graph_resource_id"])),
            capability_id=UUID(str(context["capability_id"])),
            requester_issuer=requester_issuer,
            requester_subject=requester_subject,
            operation=scenario.action_operation,
            parameters=scenario.action_parameters,
            expected={
                "simulation": True,
                "metrics": scenario.expected_after_metrics,
                **scenario.expected,
            },
            preconditions=scenario.preconditions,
            postconditions=scenario.postconditions,
            risk=scenario.action_risk,
            environment=connector.environment,
            simulation=True,
            policy_version=POLICY_VERSION,
            proposal_hash=proposal_hash,
            status="approval_waiting",
            created_at=now,
        )
        approval = ApprovalRequestRecord(
            id=approval_id,
            tenant_id=investigation.tenant_id,
            proposal_id=proposal_id,
            requester_issuer=requester_issuer,
            requester_subject=requester_subject,
            status=ApprovalStatus.PENDING,
            approval=binding,
            approval_hash=approval_hash,
            expires_at=expiry,
            decided_by_issuer=None,
            decided_by_subject=None,
            decision_reason=None,
            decided_at=None,
            created_at=now,
        )
        workflow = WorkflowRunRecord(
            id=workflow_id,
            tenant_id=investigation.tenant_id,
            proposal_id=proposal_id,
            approval_id=approval_id,
            idempotency_key=f"m1:{approval_hash}",
            status=WorkflowStatus.APPROVAL_WAITING,
            state_history=["proposed", "approval_waiting"],
            before_metrics=None,
            after_metrics=None,
            execution_receipt=None,
            verification=None,
            failure=None,
            started_at=now,
            completed_at=None,
        )
        return await self._repository.create_bundle(proposal, approval, workflow)

    async def decide(
        self,
        approval_id: UUID,
        request: ApprovalDecision,
        *,
        actor_issuer: str,
        actor_subject: str,
    ) -> ApprovalDecisionResponse:
        approval = await self._repository.get_approval(approval_id, lock=True)
        if approval is None:
            raise WorkflowNotFoundError("approval was not found")
        proposal = await self._repository.get_proposal(approval.proposal_id, lock=True)
        if proposal is None:
            raise WorkflowNotFoundError("proposal was not found")
        workflow = await self._repository.workflow_for_approval(approval.id)
        if workflow is None:
            raise WorkflowNotFoundError("workflow was not found")
        if approval.status is not ApprovalStatus.PENDING:
            raise WorkflowPolicyError("approval is no longer pending")
        now = self._clock()
        if approval.expires_at <= now:
            expired = await self._repository.update_approval_decision(
                approval.id,
                status=ApprovalStatus.EXPIRED.value,
                decided_by_issuer=actor_issuer,
                decided_by_subject=actor_subject,
                reason="approval expired",
            )
            cancelled = await self._repository.update_workflow_status(
                workflow.id,
                status=WorkflowStatus.CANCELLED,
                failure={"reason": "approval_expired"},
            )
            await self._repository.update_proposal_status(proposal.id, status="cancelled")
            return ApprovalDecisionResponse(approval=expired, workflow_run=cancelled)
        if not request.approved:
            rejected = await self._repository.update_approval_decision(
                approval.id,
                status=ApprovalStatus.REJECTED.value,
                decided_by_issuer=actor_issuer,
                decided_by_subject=actor_subject,
                reason=request.reason,
            )
            cancelled = await self._repository.update_workflow_status(
                workflow.id,
                status=WorkflowStatus.CANCELLED,
                failure={"reason": request.reason or "approval_rejected"},
            )
            await self._repository.update_proposal_status(proposal.id, status="cancelled")
            return ApprovalDecisionResponse(approval=rejected, workflow_run=cancelled)
        requester = f"{approval.requester_issuer}:{approval.requester_subject}"
        approver = f"{actor_issuer}:{actor_subject}"
        if requester == approver:
            raise WorkflowPolicyError("the requester cannot approve their own action")
        if request.approval is None or request.approval_hash is None:
            raise WorkflowPolicyError("the exact approval data and hash are required")
        canonical_request = _hash(request.approval.model_dump(mode="json"))
        canonical_stored = _hash(approval.approval.model_dump(mode="json"))
        if (
            request.approval != approval.approval
            or request.approval_hash != approval.approval_hash
            or canonical_request != canonical_stored
            or canonical_stored != approval.approval_hash
        ):
            raise WorkflowPolicyError("approval data does not match the exact approved action")
        expected = self._expected_binding(proposal, approval)
        if expected != approval.approval:
            raise WorkflowPolicyError("proposal changed after approval was issued")
        approved = await self._repository.update_approval_decision(
            approval.id,
            status=ApprovalStatus.APPROVED.value,
            decided_by_issuer=actor_issuer,
            decided_by_subject=actor_subject,
            reason=request.reason,
        )
        await self._repository.update_proposal_status(proposal.id, status="approved")
        await self._repository.update_workflow_status(
            workflow.id,
            status=WorkflowStatus.APPROVED,
        )
        executed = await self.execute(workflow.id, idempotency_key=workflow.idempotency_key)
        return ApprovalDecisionResponse(approval=approved, workflow_run=executed)

    async def execute(
        self,
        workflow_id: UUID,
        *,
        idempotency_key: str,
    ) -> WorkflowRunRecord:
        workflow = await self._repository.lock_workflow(workflow_id)
        if workflow is None:
            raise WorkflowNotFoundError("workflow was not found")
        if idempotency_key != workflow.idempotency_key:
            raise WorkflowPolicyError("workflow idempotency key does not match")
        if workflow.status in {
            WorkflowStatus.VERIFIED,
            WorkflowStatus.FAILED,
            WorkflowStatus.CANCELLED,
        }:
            return workflow
        if workflow.status is not WorkflowStatus.APPROVED:
            raise WorkflowPolicyError("workflow is not approved")
        proposal = await self._repository.get_proposal(workflow.proposal_id, lock=True)
        approval = await self._repository.get_approval(workflow.approval_id)
        if proposal is None or approval is None:
            raise WorkflowNotFoundError("approved workflow binding was not found")
        if approval.status is not ApprovalStatus.APPROVED:
            raise WorkflowPolicyError("workflow approval is not approved")
        if approval.expires_at <= self._clock():
            await self._repository.update_approval_decision(
                approval.id,
                status=ApprovalStatus.EXPIRED.value,
                decided_by_issuer=approval.decided_by_issuer or approval.requester_issuer,
                decided_by_subject=approval.decided_by_subject or approval.requester_subject,
                reason="approval expired before execution",
            )
            await self._repository.update_proposal_status(proposal.id, status="cancelled")
            return await self._repository.update_workflow_status(
                workflow.id,
                status=WorkflowStatus.CANCELLED,
                failure={"reason": "approval_expired_before_execution", "live_call": False},
            )
        if approval.approval_hash != _hash(approval.approval.model_dump(mode="json")):
            raise WorkflowPolicyError("approval hash is invalid")
        if approval.approval != self._expected_binding(proposal, approval):
            raise WorkflowPolicyError("workflow action changed after approval")
        scenario = self._scenario_for_proposal(proposal)
        context = await self._repository.proposal_context(proposal.id)
        if context is None:
            raise WorkflowNotFoundError("workflow connector context was not found")
        connector = _connector(context)
        adapter = self._adapters.get(connector.adapter_key)
        if adapter is None or not adapter.simulation_only or not connector.simulation:
            return await self._repository.update_workflow_status(
                workflow.id,
                status=WorkflowStatus.FAILED,
                failure={"reason": "live_or_unapproved_connector_rejected", "live_call": False},
            )
        if (
            str(context["target_key"]) != approval.approval.target_key
            or connector.environment != approval.approval.environment
        ):
            return await self._repository.update_workflow_status(
                workflow.id,
                status=WorkflowStatus.FAILED,
                failure={"reason": "connector_target_environment_changed", "live_call": False},
            )
        if context.get("target_onboarding_status") != "ready":
            return await self._repository.update_workflow_status(
                workflow.id,
                status=WorkflowStatus.FAILED,
                failure={"reason": "connector_target_not_ready", "live_call": False},
            )
        if int(str(context["target_auth_revision"])) != approval.approval.target_auth_revision:
            return await self._repository.update_workflow_status(
                workflow.id,
                status=WorkflowStatus.FAILED,
                failure={"reason": "connector_target_authentication_changed", "live_call": False},
            )
        await self._repository.update_workflow_status(
            workflow.id,
            status=WorkflowStatus.EXECUTING,
        )
        target_key = str(context["target_key"])
        try:
            before = await adapter.read(connector, target_key=target_key, scenario=scenario)
            after, receipt = await adapter.execute(
                connector,
                proposal,
                target_key=target_key,
                scenario=scenario,
            )
            verification = self._verifier.verify(
                scenario,
                operation=proposal.operation,
                parameters=proposal.parameters,
                before=before,
                after=after,
            )
        except (PermissionError, TypeError, ValueError) as exc:
            return await self._repository.update_workflow_status(
                workflow.id,
                status=WorkflowStatus.FAILED,
                failure={"reason": str(exc), "live_call": False},
            )
        if not verification.passed:
            return await self._repository.update_workflow_status(
                workflow.id,
                status=WorkflowStatus.FAILED,
                before_metrics=before,
                after_metrics=after,
                execution_receipt=receipt,
                verification=verification.model_dump(mode="json"),
                failure={"reason": verification.reason, "live_call": False},
            )
        return await self._repository.update_workflow_status(
            workflow.id,
            status=WorkflowStatus.VERIFIED,
            before_metrics=before,
            after_metrics=after,
            execution_receipt=receipt,
            verification=verification.model_dump(mode="json"),
        )

    async def get_workflow(self, workflow_id: UUID) -> WorkflowRunRecord:
        workflow = await self._repository.get_workflow(workflow_id)
        if workflow is None:
            raise WorkflowNotFoundError("workflow was not found")
        return workflow

    async def get_approval(self, approval_id: UUID) -> ApprovalRequestRecord:
        approval = await self._repository.get_approval(approval_id)
        if approval is None:
            raise WorkflowNotFoundError("approval was not found")
        return approval

    async def list_approvals(self) -> list[ApprovalRequestRecord]:
        return await self._repository.list_approvals()

    def _scenario_for_proposal(self, proposal: RemediationProposalRecord) -> ScenarioDefinition:
        selected = [
            scenario
            for scenario in self._scenarios.list()
            if scenario.action_operation == proposal.operation
            and scenario.action_parameters == proposal.parameters
        ]
        if len(selected) != 1:
            raise WorkflowPolicyError("proposal does not map to exactly one deterministic scenario")
        return selected[0]

    @staticmethod
    def _validate_investigation(investigation: InvestigationRecord) -> None:
        if investigation.status is not InvestigationStatus.COMPLETED:
            raise WorkflowPolicyError("only completed investigations can propose actions")
        recommendation = next(
            (
                finding
                for finding in investigation.findings
                if finding.kind is FindingKind.RECOMMENDATION and investigation.confidence >= 0.9
            ),
            None,
        )
        if (
            recommendation is None
            or "Propose the bounded simulation action" not in recommendation.statement
        ):
            raise WorkflowPolicyError("investigation does not support an action proposal")

    @staticmethod
    def _validate_context(
        context: dict[str, object],
        investigation: InvestigationRecord,
        scenario: ScenarioDefinition,
    ) -> None:
        if UUID(str(context["connector_id"])) != investigation.connector_id:
            raise WorkflowPolicyError("connector context changed")
        if UUID(str(context["graph_resource_id"])) != investigation.resource_id:
            raise WorkflowPolicyError("resource context changed")
        if (
            context.get("target_onboarding_status") != "ready"
            or int(str(context.get("target_auth_revision", 0))) <= 0
        ):
            raise WorkflowPolicyError("the selected target is not onboarded and authenticated")
        selector = context.get("capability_target_selector_metadata")
        if not isinstance(selector, dict):
            raise WorkflowPolicyError("target selector metadata is invalid")
        target_key = selector.get("target_key")
        if target_key != context.get("target_key"):
            raise WorkflowPolicyError("capability target selector does not match the graph target")
        if (
            context["capability_operation"] != "write"
            or context["capability_original_tool"] != scenario.action_operation
            or context["capability_semantic_class"] != scenario.action_semantic_class
        ):
            raise WorkflowPolicyError("exact action capability is not governed")

    @staticmethod
    def _expected_binding(
        proposal: RemediationProposalRecord,
        approval: ApprovalRequestRecord,
    ) -> ApprovalBinding:
        return ApprovalBinding(
            proposal_id=proposal.id,
            tenant_id=proposal.tenant_id,
            requester_issuer=proposal.requester_issuer,
            requester_subject=proposal.requester_subject,
            agent_id=proposal.agent_id,
            agent_definition_id=proposal.agent_definition_id,
            connector_id=proposal.connector_id,
            target_id=proposal.target_id,
            target_key=proposal.target_key,
            target_auth_revision=proposal.target_auth_revision,
            environment=proposal.environment,
            operation=proposal.operation,
            parameters=proposal.parameters,
            policy_version=proposal.policy_version,
            expires_at=approval.expires_at,
            preconditions=proposal.preconditions,
            postconditions=proposal.postconditions,
        )


def _connector(context: dict[str, object]) -> ConnectorRecord:
    return ConnectorRecord.model_validate(
        {
            "id": context["connector_id"] if "connector_id" in context else context["id"],
            "tenant_id": context["tenant_id"],
            "name": context.get("connector_name", context.get("name")),
            "environment": context.get(
                "connector_environment",
                context.get("environment"),
            ),
            "simulation": context.get(
                "connector_simulation",
                context.get("simulation"),
            ),
            "transport": context.get(
                "connector_transport",
                context.get("transport"),
            ),
            "adapter_key": context.get(
                "connector_adapter_key",
                context.get("adapter_key"),
            ),
            "status": context.get("connector_status", context.get("status")),
            "credential_ref": context.get("credential_ref"),
            "created_at": context["created_at"],
            "updated_at": context["updated_at"],
        }
    )


def _hash(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
