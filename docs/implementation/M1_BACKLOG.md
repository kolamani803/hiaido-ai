# M1 MVP vertical-slice backlog

**Conditional baseline:** `M1-BASELINE-1`
**Activation date:** 2026-12-25
**Sponsor authorization:** User instruction "Proceed" (reversible foundation work)

## Scope and exit rule

M1 is the first implementation phase and is frozen at Gate 1. It is complete only
when the following work together with passing CI evidence. No section 27 backlog
feature may start before this exit gate.

| ID | Deliverable | Acceptance criteria | Dependencies | Owner | Status |
|---|---|---|---|---|---|
| M1-001 | Authentication, demo tenant and test customer, RBAC basics | Authenticated scoped requests; two tenants; negative access tests | Conditional G1 | Identity | Implemented; conditional gate |
| M1-002 | PostgreSQL tenant schema, migrations and RLS | Runtime role cannot forge or cross tenant through direct/API access | M1-001 | Data/Security | Implemented; 6 RLS tests |
| M1-003 | Scoped audit trail | Identity/connector review events are hash-chained and append-only | M1-001/002 | Trust | Implemented foundation |
| M1-004 | Connector registry and lifecycle | Synthetic MCP-compatible in-process reference registered safely | M1-001/002/003 | Integration | Implemented; live transport deferred |
| M1-005 | Discovery and manifest versioning | Five targets, randomized tools, selectors, drift and write disable | M1-004 | Capability | Implemented; 10 DB tests |
| M1-006 | Minimal Intelligence Graph | Resources/dependencies traversable with target, provenance, evidence and confidence | M1-005 | Intelligence | Implemented; 13 integration tests |
| M1-007 | Governed read-only domain agent | Factory, allowlist, immutable capability binding, simulation-only deterministic execution | M1-005/002 | Agent | Implemented |
| M1-008 | Generated AutoDash dashboard | Declarative schema, target-resolved bindings, no arbitrary code | M1-005 | Dashboard | Implemented |
| M1-009 | Command Center high-CPU investigation | Plan, evidence, observations/hypotheses/recommendation; authenticated API journey | M1-006/007/008 | Orchestration/UX | Implemented; browser evidence |
| M1-010 | Approved simulated remediation | Exact actor/target/params binding; simulation-only; expiry and self-approval checks | M1-003/007/009 | Workflow/Policy | Implemented |
| M1-011 | Independent verification and incident update | Independent before/after verifier, workflow state and audit evidence | M1-010 | Workflow | Implemented; verified UI result |
| M1-012 | Required acceptance tests and recovery | Tenant isolation, approval invalidation, simulation safety, and restart recovery pass | All | QA/Security | Implemented; independent gate pending |

## M1 exit evidence

- Unknown compatible MCP reference server produces a useful manifest without
  connector-specific frontend or agent code.
- High-CPU simulation completes connect → discover → graph → agent → dashboard →
  investigation → approval → simulated action → independent verification.
- Cross-tenant reads, writes, queues, caches, files, delegation and dashboards fail.
- Model-supplied target values are ignored and server-resolved selectors are recorded.
- Changed approval parameters fail validation and cannot execute.
- Every simulated screen and export is visibly labelled SIMULATION.
- Evidence, screenshots, test reports and limitations are linked from
  `../release/ACCEPTANCE_EVIDENCE.md`.

## Explicitly outside M1

Production integrations, live model behavior, autonomous permissions beyond the
single governed read-only agent, the full AutoDash studio, A2A publication beyond a
testable M1 contract, digital twin, earned autonomy, value ledger, and every feature
in specification section 27.
