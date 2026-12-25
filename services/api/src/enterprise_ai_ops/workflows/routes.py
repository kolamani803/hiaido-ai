from collections.abc import Mapping
from typing import Annotated, cast
from uuid import UUID

from enterprise_ai_ops_security.identity import RequestIdentity, Role
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.api.dependencies import get_request_identity
from enterprise_ai_ops.api.errors import (
    InvalidRequestError,
    PolicyDeniedError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from enterprise_ai_ops.audit import AuditWriter
from enterprise_ai_ops.investigations.repository import PostgresInvestigationRepository
from enterprise_ai_ops.workflows.adapters import SimulationRemediationAdapter
from enterprise_ai_ops.workflows.contracts import (
    ActionProposalCreate,
    ActionProposalResponse,
    ApprovalDecision,
    ApprovalDecisionResponse,
    ApprovalRequestRecord,
    WorkflowExecuteRequest,
    WorkflowRunRecord,
)
from enterprise_ai_ops.workflows.repository import PostgresWorkflowRepository
from enterprise_ai_ops.workflows.service import (
    WorkflowNotFoundError,
    WorkflowPolicyError,
    WorkflowService,
)

router = APIRouter(prefix="/api/v1", tags=["workflows"])


async def get_workflow_service(
    request: Request,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
) -> WorkflowService:
    session = getattr(request.state, "database_session", None)
    if not isinstance(session, AsyncSession):
        raise ServiceUnavailableError("Workflow persistence requires a request session.")
    adapters = cast(
        Mapping[str, SimulationRemediationAdapter],
        request.app.state.remediation_adapters,
    )
    return WorkflowService(
        PostgresWorkflowRepository(session, identity.tenant_id),
        PostgresInvestigationRepository(session, identity.tenant_id),
        adapters,
    )


def _require(identity: RequestIdentity, role: Role) -> None:
    try:
        identity.require_role(role)
    except PermissionError as exc:
        raise PolicyDeniedError() from exc


async def _audit(
    request: Request,
    identity: RequestIdentity,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None,
    metadata: dict[str, object],
) -> None:
    session = cast(AsyncSession, request.state.database_session)
    await AuditWriter(session).append(
        tenant_id=identity.tenant_id,
        actor_issuer=identity.principal.issuer,
        actor_subject=identity.principal.subject,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome="succeeded",
        correlation_id=request.state.correlation_id,
        metadata=metadata,
    )
    transaction = request.state.database_transaction
    if transaction.is_active:
        await transaction.commit()


@router.post("/actions", response_model=ActionProposalResponse, status_code=201)
async def propose_action(
    request: Request,
    value: ActionProposalCreate,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[WorkflowService, Depends(get_workflow_service)],
) -> ActionProposalResponse:
    _require(identity, Role.OPERATOR)
    try:
        result = await service.propose(
            value,
            requester_issuer=identity.principal.issuer,
            requester_subject=identity.principal.subject,
        )
    except WorkflowNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    except WorkflowPolicyError as exc:
        raise PolicyDeniedError(str(exc)) from exc
    await _audit(
        request,
        identity,
        action="action.propose",
        resource_type="remediation_proposal",
        resource_id=str(result.proposal.id),
        metadata={
            "operation": result.proposal.operation,
            "simulation": result.proposal.simulation,
            "approval_id": str(result.approval.id),
            "approval_hash": result.approval.approval_hash,
        },
    )
    return result


@router.get("/approvals", response_model=list[ApprovalRequestRecord])
@router.get("/approvals/inbox", response_model=list[ApprovalRequestRecord])
async def approval_inbox(
    request: Request,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[WorkflowService, Depends(get_workflow_service)],
) -> list[ApprovalRequestRecord]:
    _require(identity, Role.APPROVER)
    result = await service.list_approvals()
    await _audit(
        request,
        identity,
        action="approval.inbox.read",
        resource_type="approval_request",
        resource_id=None,
        metadata={"count": len(result)},
    )
    return result


@router.get("/approvals/{approval_id}", response_model=ApprovalRequestRecord)
async def get_approval(
    request: Request,
    approval_id: UUID,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[WorkflowService, Depends(get_workflow_service)],
) -> ApprovalRequestRecord:
    _require(identity, Role.APPROVER)
    try:
        result = await service.get_approval(approval_id)
    except WorkflowNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    await _audit(
        request,
        identity,
        action="approval.read",
        resource_type="approval_request",
        resource_id=str(approval_id),
        metadata={"status": result.status.value},
    )
    return result


@router.post(
    "/approvals/{approval_id}/decision",
    response_model=ApprovalDecisionResponse,
)
async def decide_approval(
    request: Request,
    approval_id: UUID,
    value: ApprovalDecision,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[WorkflowService, Depends(get_workflow_service)],
) -> ApprovalDecisionResponse:
    _require(identity, Role.APPROVER)
    try:
        result = await service.decide(
            approval_id,
            value,
            actor_issuer=identity.principal.issuer,
            actor_subject=identity.principal.subject,
        )
    except WorkflowNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    except WorkflowPolicyError as exc:
        raise InvalidRequestError(str(exc)) from exc
    await _audit(
        request,
        identity,
        action="approval.decide",
        resource_type="approval_request",
        resource_id=str(approval_id),
        metadata={
            "approved": value.approved,
            "approval_status": result.approval.status.value,
            "workflow_status": result.workflow_run.status.value,
            "workflow_id": str(result.workflow_run.id),
        },
    )
    return result


@router.post(
    "/workflow-runs/{workflow_id}/execute",
    response_model=WorkflowRunRecord,
)
async def execute_workflow(
    request: Request,
    workflow_id: UUID,
    value: WorkflowExecuteRequest,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[WorkflowService, Depends(get_workflow_service)],
) -> WorkflowRunRecord:
    _require(identity, Role.OPERATOR)
    try:
        result = await service.execute(
            workflow_id,
            idempotency_key=value.idempotency_key,
        )
    except WorkflowNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    except WorkflowPolicyError as exc:
        raise InvalidRequestError(str(exc)) from exc
    await _audit(
        request,
        identity,
        action="workflow.execute",
        resource_type="workflow_run",
        resource_id=str(workflow_id),
        metadata={
            "status": result.status.value,
            "idempotent_result": True,
        },
    )
    return result


@router.get("/workflow-runs/{workflow_id}", response_model=WorkflowRunRecord)
async def get_workflow_run(
    request: Request,
    workflow_id: UUID,
    identity: Annotated[RequestIdentity, Depends(get_request_identity)],
    service: Annotated[WorkflowService, Depends(get_workflow_service)],
) -> WorkflowRunRecord:
    try:
        result = await service.get_workflow(workflow_id)
    except WorkflowNotFoundError as exc:
        raise ResourceNotFoundError() from exc
    await _audit(
        request,
        identity,
        action="workflow.read",
        resource_type="workflow_run",
        resource_id=str(workflow_id),
        metadata={"status": result.status.value},
    )
    return result
