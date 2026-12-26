# Decisions pending

| ID | Decision / question | Needed by | Owner | Severity / blocker | Disposition |
|---|---|---|---|---|---|
| DP-001 | Confirm current hosting choice and home region through ADR before production; M1 remains local/single-region | Before production | Platform/Product | Not an M1 gate | Deferred |
| DP-002 | Approve ADR-0001 through ADR-0005 and the M1 architecture package | G1 | Architecture/Security/Product | Blocking M1 | Open human gate |
| DP-003 | Select IdP test tenant; local Keycloak is the fallback | Before SSO test | Identity | Non-blocking M1 foundation | Open |
| DP-004 | Provide model-provider key and terms when live evaluation is approved; deterministic fake provider is the default | Live evaluation | Product/Security | Non-blocking CI | Deferred |
| DP-005 | Provide reference MCP and customer lab access | Real integration | Customer/Platform | Non-blocking simulation | Deferred |
| DP-006 | Confirm legal/licensing and provider terms | Commercial release | Legal | Blocking launch | Open |
| DP-007 | Authorize production/public deployment and provide cloud account/domain | Production gate | Product/Security | Public preview selected as Render; production remains blocked | Partially resolved: preview only |
| DP-008 | Appoint product owner, architect, security approver, and QA owner | G1 | Leadership | Blocking sign-off | Open |

An unanswered question cannot be inferred from a conventional choice. Once resolved,
update the relevant tracker/ADR and record date, approver, and evidence.
