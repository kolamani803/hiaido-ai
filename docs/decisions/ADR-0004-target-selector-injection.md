# ADR-0004: Inject server-owned target selectors

- Status: Proposed (architecture sign-off pending)
- Date: 2026-12-25
- Supersedes: None

## Decision

Workflow execution APIs accept semantic intent and policy context, not provider
endpoints, credentials, arbitrary model IDs, or connector implementations. A
server-owned selector interface is dependency-injected into the execution module.
It resolves an approved immutable target binding from trusted configuration, tenant
policy, workflow definition, and capability requirements.

## Consequences

- Test doubles can exercise orchestration without network access.
- Selector responses are validated as complete, authorized, and side-effect-safe.
- Raw client target fields are rejected rather than ignored.
- Connector/provider changes remain auditable configuration changes.
- Arbitrary URL routing and unrestricted model selection are not supported.

## Reversal criteria

Change only if a reviewed requirement demonstrates user-controlled selection and
supplies equivalent policy, egress, tenancy, credential, and audit safeguards.
