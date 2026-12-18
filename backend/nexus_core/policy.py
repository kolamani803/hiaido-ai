"""Deterministic policy gate. Model output is never an authorization decision."""
from dataclasses import dataclass
from .contracts import ActionProposal, PolicyDecision, RiskLevel

@dataclass(frozen=True)
class Principal:
    tenant_id: str
    user_id: str
    permissions: frozenset[str]

@dataclass(frozen=True)
class IntegrationPolicy:
    tenant_id: str
    integration_id: str
    approved: bool
    enabled: bool
    allowed_tools: frozenset[str]
    access_mode: str = "read_only"
    allow_high_risk: bool = False
    allow_destructive: bool = False

class PolicyEngine:
    """Fail-closed authorization for every proposed external tool invocation."""
    def evaluate(self, principal: Principal, integration: IntegrationPolicy,
                 proposal: ActionProposal) -> PolicyDecision:
        def deny(reason: str) -> PolicyDecision:
            return PolicyDecision(allowed=False, requires_approval=False,
                                  reason=reason, risk=proposal.risk)

        if principal.tenant_id != proposal.tenant_id or integration.tenant_id != proposal.tenant_id:
            return deny("Tenant boundary mismatch")
        if principal.user_id != proposal.actor_id:
            return deny("Actor identity mismatch")
        if not integration.enabled or not integration.approved:
            return deny("Integration is not enabled and administrator-approved")
        if integration.integration_id != proposal.integration_id:
            return deny("Integration identity mismatch")
        if proposal.tool_name not in integration.allowed_tools:
            return deny("Tool is not on the integration allow-list")
        if "integrations:invoke" not in principal.permissions:
            return deny("Principal lacks integrations:invoke permission")

        if proposal.risk == RiskLevel.READ:
            if integration.access_mode not in ("read_only", "approval_required"):
                return deny("Unsupported integration access mode")
            return PolicyDecision(allowed=True, reason="Approved read-only operation", risk=proposal.risk)

        if integration.access_mode != "approval_required":
            return deny("Integration is configured read-only")
        if "actions:propose" not in principal.permissions:
            return deny("Principal lacks actions:propose permission")
        if proposal.risk == RiskLevel.DESTRUCTIVE:
            if not integration.allow_destructive or "actions:approve_destructive" not in principal.permissions:
                return deny("Destructive actions are disabled or caller lacks elevated permission")
            return PolicyDecision(allowed=True, requires_approval=True,
                                  reason="Destructive action requires elevated human approval", risk=proposal.risk)
        if proposal.risk == RiskLevel.HIGH:
            if not integration.allow_high_risk:
                return deny("High-risk actions are disabled by integration policy")
            return PolicyDecision(allowed=True, requires_approval=True,
                                  reason="High-risk action requires human approval", risk=proposal.risk)
        return PolicyDecision(allowed=True, requires_approval=True,
                              reason="Write operation requires human approval", risk=proposal.risk)
