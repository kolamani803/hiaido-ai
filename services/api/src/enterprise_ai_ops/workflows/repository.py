import json
from typing import Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.connectors.contracts import JsonObject
from enterprise_ai_ops.workflows.contracts import (
    ActionProposalResponse,
    ApprovalRequestRecord,
    RemediationProposalRecord,
    WorkflowRunRecord,
    WorkflowStatus,
)


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class WorkflowActionContext(Protocol):
    connector_id: UUID
    connector_name: str
    connector_environment: str
    connector_simulation: bool
    connector_transport: str
    connector_adapter_key: str
    connector_status: str
    target_id: UUID
    target_key: str
    target_selector_metadata: JsonObject
    capability_id: UUID
    capability_operation: str
    capability_semantic_class: str
    capability_original_tool: str
    capability_manifest_version: int
    graph_resource_id: UUID
    graph_resource_key: str


class WorkflowRepository(Protocol):
    async def action_context(
        self,
        investigation_id: UUID,
        *,
        operation: str,
        semantic_class: str,
    ) -> dict[str, object] | None: ...

    async def existing_proposal(
        self,
        proposal_hash: str,
    ) -> ActionProposalResponse | None: ...

    async def create_bundle(
        self,
        proposal: RemediationProposalRecord,
        approval: ApprovalRequestRecord,
        workflow: WorkflowRunRecord,
    ) -> ActionProposalResponse: ...

    async def get_approval(
        self,
        approval_id: UUID,
        *,
        lock: bool = False,
    ) -> ApprovalRequestRecord | None: ...

    async def list_approvals(self) -> list[ApprovalRequestRecord]: ...

    async def get_proposal(
        self,
        proposal_id: UUID,
        *,
        lock: bool = False,
    ) -> RemediationProposalRecord | None: ...

    async def update_proposal_status(
        self,
        proposal_id: UUID,
        *,
        status: str,
    ) -> RemediationProposalRecord: ...

    async def update_approval_decision(
        self,
        approval_id: UUID,
        *,
        status: str,
        decided_by_issuer: str,
        decided_by_subject: str,
        reason: str | None,
    ) -> ApprovalRequestRecord: ...

    async def update_workflow_status(
        self,
        workflow_id: UUID,
        *,
        status: WorkflowStatus,
        failure: JsonObject | None = None,
        before_metrics: JsonObject | None = None,
        after_metrics: JsonObject | None = None,
        execution_receipt: JsonObject | None = None,
        verification: JsonObject | None = None,
    ) -> WorkflowRunRecord: ...

    async def lock_workflow(
        self,
        workflow_id: UUID,
    ) -> WorkflowRunRecord | None: ...

    async def get_workflow(
        self,
        workflow_id: UUID,
    ) -> WorkflowRunRecord | None: ...

    async def workflow_for_approval(
        self,
        approval_id: UUID,
    ) -> WorkflowRunRecord | None: ...

    async def proposal_context(
        self,
        proposal_id: UUID,
    ) -> dict[str, object] | None: ...


class PostgresWorkflowRepository:
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        self._session = session
        self._tenant_id = tenant_id

    async def action_context(
        self,
        investigation_id: UUID,
        *,
        operation: str,
        semantic_class: str,
    ) -> dict[str, object] | None:
        result = await self._session.execute(
            text(
                """
                SELECT
                    connector.id AS connector_id,
                    connector.tenant_id,
                    connector.name AS connector_name,
                    connector.environment AS connector_environment,
                    connector.simulation AS connector_simulation,
                    connector.transport AS connector_transport,
                    connector.adapter_key AS connector_adapter_key,
                    connector.status AS connector_status,
                    connector.created_at,
                    connector.updated_at,
                    target.id AS target_id,
                    target.target_key,
                    target.onboarding_status AS target_onboarding_status,
                    target.auth_revision AS target_auth_revision,
                    target.selector_metadata AS target_selector_metadata,
                    capability.target_selector_metadata AS capability_target_selector_metadata,
                    capability.id AS capability_id,
                    capability.operation AS capability_operation,
                    capability.semantic_class AS capability_semantic_class,
                    capability.original_tool AS capability_original_tool,
                    manifest.version AS capability_manifest_version,
                    resource.id AS graph_resource_id,
                    resource.resource_key AS graph_resource_key
                FROM investigation
                JOIN graph_resource AS resource
                  ON resource.id = investigation.resource_id
                 AND resource.tenant_id = investigation.tenant_id
                 AND resource.connector_id = investigation.connector_id
                JOIN connector
                  ON connector.id = investigation.connector_id
                 AND connector.tenant_id = investigation.tenant_id
                JOIN execution_target AS target
                  ON target.id = resource.target_id
                 AND target.tenant_id = resource.tenant_id
                 AND target.connector_id = resource.connector_id
                JOIN capability
                  ON capability.connector_id = connector.id
                 AND capability.tenant_id = connector.tenant_id
                 AND capability.original_tool = :operation
                 AND capability.semantic_class = :semantic_class
                 AND capability.operation = 'write'
                JOIN capability_manifest AS manifest
                  ON manifest.id = capability.manifest_id
                 AND manifest.tenant_id = capability.tenant_id
                WHERE investigation.tenant_id = :tenant_id
                  AND investigation.id = :investigation_id
                  AND manifest.version = (
                    SELECT MAX(latest.version)
                    FROM capability_manifest AS latest
                    WHERE latest.tenant_id = connector.tenant_id
                      AND latest.connector_id = connector.id
                  )
                  AND target.onboarding_status = 'ready'
                  AND target.auth_revision > 0
                LIMIT 1
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "investigation_id": investigation_id,
                "operation": operation,
                "semantic_class": semantic_class,
            },
        )
        row = result.mappings().one_or_none()
        return dict(row) if row is not None else None

    async def existing_proposal(self, proposal_hash: str) -> ActionProposalResponse | None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:proposal_hash))"),
            {"proposal_hash": proposal_hash},
        )
        result = await self._session.execute(
            text(
                """
                SELECT remediation_proposal.id
                FROM remediation_proposal
                WHERE tenant_id = :tenant_id AND proposal_hash = :proposal_hash
                """
            ),
            {"tenant_id": self._tenant_id, "proposal_hash": proposal_hash},
        )
        proposal_id = result.scalar_one_or_none()
        if proposal_id is None:
            return None
        proposal = await self.get_proposal(UUID(str(proposal_id)))
        approval_result = await self._session.execute(
            text(
                """
                SELECT id FROM approval_request
                WHERE tenant_id = :tenant_id AND proposal_id = :proposal_id
                """
            ),
            {"tenant_id": self._tenant_id, "proposal_id": proposal_id},
        )
        approval_id = approval_result.scalar_one()
        approval = await self.get_approval(UUID(str(approval_id)))
        workflow_result = await self._session.execute(
            text(
                """
                SELECT id FROM workflow_run
                WHERE tenant_id = :tenant_id AND proposal_id = :proposal_id
                """
            ),
            {"tenant_id": self._tenant_id, "proposal_id": proposal_id},
        )
        workflow_id = workflow_result.scalar_one()
        workflow = await self.get_workflow(UUID(str(workflow_id)))
        if proposal is None or approval is None or workflow is None:
            raise RuntimeError("proposal bundle is incomplete")
        return ActionProposalResponse(proposal=proposal, approval=approval, workflow_run=workflow)

    async def create_bundle(
        self,
        proposal: RemediationProposalRecord,
        approval: ApprovalRequestRecord,
        workflow: WorkflowRunRecord,
    ) -> ActionProposalResponse:
        proposal_result = await self._session.execute(
            text(
                """
                INSERT INTO remediation_proposal (
                    id, tenant_id, investigation_id, agent_id, agent_definition_id,
                    connector_id, target_id, resource_id, capability_id,
                    target_key, target_auth_revision, requester_issuer, requester_subject,
                    operation, parameters,
                    expected, preconditions, postconditions, risk, simulation,
                    environment, policy_version, proposal_hash, status
                )
                VALUES (
                    :id, :tenant_id, :investigation_id, :agent_id, :agent_definition_id,
                    :connector_id, :target_id, :resource_id, :capability_id,
                    :target_key, :target_auth_revision, :requester_issuer, :requester_subject,
                    :operation,
                    CAST(:parameters AS jsonb), CAST(:expected AS jsonb),
                    CAST(:preconditions AS jsonb), CAST(:postconditions AS jsonb),
                    :risk, :simulation, :environment, :policy_version,
                    :proposal_hash, :status
                )
                RETURNING *
                """
            ),
            self._proposal_params(proposal),
        )
        stored_proposal = _proposal(dict(proposal_result.mappings().one()))
        approval_result = await self._session.execute(
            text(
                """
                INSERT INTO approval_request (
                    id, tenant_id, proposal_id, requester_issuer, requester_subject,
                    status, approval, approval_hash, expires_at
                )
                VALUES (
                    :id, :tenant_id, :proposal_id, :requester_issuer, :requester_subject,
                    'pending', CAST(:approval AS jsonb), :approval_hash, :expires_at
                )
                RETURNING *
                """
            ),
            {
                "id": approval.id,
                "tenant_id": approval.tenant_id,
                "proposal_id": approval.proposal_id,
                "requester_issuer": approval.requester_issuer,
                "requester_subject": approval.requester_subject,
                "approval": _json(approval.approval.model_dump(mode="json")),
                "approval_hash": approval.approval_hash,
                "expires_at": approval.expires_at,
            },
        )
        stored_approval = _approval(dict(approval_result.mappings().one()))
        workflow_result = await self._session.execute(
            text(
                """
                INSERT INTO workflow_run (
                    id, tenant_id, proposal_id, approval_id, idempotency_key,
                    status, state_history
                )
                VALUES (
                    :id, :tenant_id, :proposal_id, :approval_id, :idempotency_key,
                    'approval_waiting', CAST(:state_history AS jsonb)
                )
                RETURNING *
                """
            ),
            {
                "id": workflow.id,
                "tenant_id": workflow.tenant_id,
                "proposal_id": workflow.proposal_id,
                "approval_id": workflow.approval_id,
                "idempotency_key": workflow.idempotency_key,
                "state_history": _json(["proposed", "approval_waiting"]),
            },
        )
        stored_workflow = _workflow(dict(workflow_result.mappings().one()))
        return ActionProposalResponse(
            proposal=stored_proposal,
            approval=stored_approval,
            workflow_run=stored_workflow,
        )

    async def get_approval(
        self,
        approval_id: UUID,
        *,
        lock: bool = False,
    ) -> ApprovalRequestRecord | None:
        query = (
            """
            SELECT * FROM approval_request
            WHERE tenant_id = :tenant_id AND id = :approval_id
            FOR UPDATE
            """
            if lock
            else """
                SELECT * FROM approval_request
                WHERE tenant_id = :tenant_id AND id = :approval_id
                """
        )
        result = await self._session.execute(
            text(query),
            {"tenant_id": self._tenant_id, "approval_id": approval_id},
        )
        row = result.mappings().one_or_none()
        return _approval(dict(row)) if row is not None else None

    async def list_approvals(self) -> list[ApprovalRequestRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM approval_request
                WHERE tenant_id = :tenant_id
                ORDER BY created_at, id
                """
            ),
            {"tenant_id": self._tenant_id},
        )
        return [_approval(dict(row)) for row in result.mappings()]

    async def get_proposal(
        self,
        proposal_id: UUID,
        *,
        lock: bool = False,
    ) -> RemediationProposalRecord | None:
        query = (
            """
            SELECT * FROM remediation_proposal
            WHERE tenant_id = :tenant_id AND id = :proposal_id
            FOR UPDATE
            """
            if lock
            else """
                SELECT * FROM remediation_proposal
                WHERE tenant_id = :tenant_id AND id = :proposal_id
                """
        )
        result = await self._session.execute(
            text(query),
            {"tenant_id": self._tenant_id, "proposal_id": proposal_id},
        )
        row = result.mappings().one_or_none()
        return _proposal(dict(row)) if row is not None else None

    async def update_proposal_status(
        self,
        proposal_id: UUID,
        *,
        status: str,
    ) -> RemediationProposalRecord:
        result = await self._session.execute(
            text(
                """
                UPDATE remediation_proposal
                SET status = :status
                WHERE tenant_id = :tenant_id AND id = :proposal_id
                RETURNING *
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "proposal_id": proposal_id,
                "status": status,
            },
        )
        return _proposal(dict(result.mappings().one()))

    async def update_approval_decision(
        self,
        approval_id: UUID,
        *,
        status: str,
        decided_by_issuer: str,
        decided_by_subject: str,
        reason: str | None,
    ) -> ApprovalRequestRecord:
        result = await self._session.execute(
            text(
                """
                UPDATE approval_request
                SET status = :status,
                    decided_by_issuer = :issuer,
                    decided_by_subject = :subject,
                    decision_reason = :reason,
                    decided_at = CURRENT_TIMESTAMP
                WHERE tenant_id = :tenant_id AND id = :approval_id
                RETURNING *
                """
            ),
            {
                "status": status,
                "issuer": decided_by_issuer,
                "subject": decided_by_subject,
                "reason": reason,
                "tenant_id": self._tenant_id,
                "approval_id": approval_id,
            },
        )
        return _approval(dict(result.mappings().one()))

    async def update_workflow_status(
        self,
        workflow_id: UUID,
        *,
        status: WorkflowStatus,
        failure: JsonObject | None = None,
        before_metrics: JsonObject | None = None,
        after_metrics: JsonObject | None = None,
        execution_receipt: JsonObject | None = None,
        verification: JsonObject | None = None,
    ) -> WorkflowRunRecord:
        result = await self._session.execute(
            text(
                """
                UPDATE workflow_run
                SET status = :status,
                    state_history = state_history
                        || jsonb_build_array(CAST(:status_text AS text)),
                    failure = CASE WHEN :has_failure THEN CAST(:failure AS jsonb) ELSE failure END,
                    before_metrics = CASE
                        WHEN :has_before THEN CAST(:before_metrics AS jsonb)
                        ELSE before_metrics
                    END,
                    after_metrics = CASE
                        WHEN :has_after THEN CAST(:after_metrics AS jsonb)
                        ELSE after_metrics
                    END,
                    execution_receipt = CASE
                        WHEN :has_receipt THEN CAST(:execution_receipt AS jsonb)
                        ELSE execution_receipt
                    END,
                    verification = CASE
                        WHEN :has_verification THEN CAST(:verification AS jsonb)
                        ELSE verification
                    END,
                    completed_at = CASE
                        WHEN CAST(:status_text AS text) IN (
                            'verified', 'failed', 'cancelled'
                        )
                        THEN CURRENT_TIMESTAMP
                        ELSE completed_at
                    END
                WHERE tenant_id = :tenant_id AND id = :workflow_id
                RETURNING *
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "workflow_id": workflow_id,
                "status": status.value,
                "status_text": status.value,
                "has_failure": failure is not None,
                "failure": _json(failure) if failure is not None else "{}",
                "has_before": before_metrics is not None,
                "before_metrics": _json(before_metrics) if before_metrics is not None else "{}",
                "has_after": after_metrics is not None,
                "after_metrics": _json(after_metrics) if after_metrics is not None else "{}",
                "has_receipt": execution_receipt is not None,
                "execution_receipt": (
                    _json(execution_receipt) if execution_receipt is not None else "{}"
                ),
                "has_verification": verification is not None,
                "verification": _json(verification) if verification is not None else "{}",
            },
        )
        return _workflow(dict(result.mappings().one()))

    async def lock_workflow(self, workflow_id: UUID) -> WorkflowRunRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM workflow_run
                WHERE tenant_id = :tenant_id AND id = :workflow_id
                FOR UPDATE
                """
            ),
            {"tenant_id": self._tenant_id, "workflow_id": workflow_id},
        )
        row = result.mappings().one_or_none()
        return _workflow(dict(row)) if row is not None else None

    async def get_workflow(self, workflow_id: UUID) -> WorkflowRunRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM workflow_run
                WHERE tenant_id = :tenant_id AND id = :workflow_id
                """
            ),
            {"tenant_id": self._tenant_id, "workflow_id": workflow_id},
        )
        row = result.mappings().one_or_none()
        return _workflow(dict(row)) if row is not None else None

    async def workflow_for_approval(self, approval_id: UUID) -> WorkflowRunRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM workflow_run
                WHERE tenant_id = :tenant_id AND approval_id = :approval_id
                """
            ),
            {"tenant_id": self._tenant_id, "approval_id": approval_id},
        )
        row = result.mappings().one_or_none()
        return _workflow(dict(row)) if row is not None else None

    async def proposal_context(self, proposal_id: UUID) -> dict[str, object] | None:
        result = await self._session.execute(
            text(
                """
                SELECT
                    connector.*, target.target_key,
                    target.onboarding_status AS target_onboarding_status,
                    target.auth_revision AS target_auth_revision,
                    proposal.operation AS approved_operation,
                    proposal.parameters AS approved_parameters
                FROM remediation_proposal AS proposal
                JOIN connector
                  ON connector.id = proposal.connector_id
                 AND connector.tenant_id = proposal.tenant_id
                JOIN execution_target AS target
                  ON target.id = proposal.target_id
                 AND target.tenant_id = proposal.tenant_id
                 AND target.connector_id = proposal.connector_id
                WHERE proposal.tenant_id = :tenant_id AND proposal.id = :proposal_id
                """
            ),
            {"tenant_id": self._tenant_id, "proposal_id": proposal_id},
        )
        row = result.mappings().one_or_none()
        return dict(row) if row is not None else None

    @staticmethod
    def _proposal_params(proposal: RemediationProposalRecord) -> dict[str, object]:
        return {
            **proposal.model_dump(mode="json"),
            "parameters": _json(proposal.parameters),
            "expected": _json(proposal.expected),
            "preconditions": _json(proposal.preconditions),
            "postconditions": _json(proposal.postconditions),
        }


def _proposal(row: dict[str, object]) -> RemediationProposalRecord:
    return RemediationProposalRecord.model_validate(
        {
            **row,
            "parameters": _load(row["parameters"]),
            "expected": _load(row["expected"]),
            "preconditions": _load(row["preconditions"]),
            "postconditions": _load(row["postconditions"]),
        }
    )


def _approval(row: dict[str, object]) -> ApprovalRequestRecord:
    return ApprovalRequestRecord.model_validate({**row, "approval": _load(row["approval"])})


def _workflow(row: dict[str, object]) -> WorkflowRunRecord:
    return WorkflowRunRecord.model_validate(
        {
            **row,
            "state_history": _load(row["state_history"]),
            "before_metrics": _load(row["before_metrics"]) if row["before_metrics"] else None,
            "after_metrics": _load(row["after_metrics"]) if row["after_metrics"] else None,
            "execution_receipt": (
                _load(row["execution_receipt"]) if row["execution_receipt"] else None
            ),
            "verification": _load(row["verification"]) if row["verification"] else None,
            "failure": _load(row["failure"]) if row["failure"] else None,
        }
    )


def _load(value: object) -> object:
    return json.loads(value) if isinstance(value, str) else value
