# ADR-0001: M1 modular monolith

- Status: Proposed (architecture sign-off pending)
- Date: 2026-12-25
- Supersedes: None

## Context

M1 needs strict module, tenancy, audit, and policy boundaries without claiming
distributed-system maturity. Separate services would add deployment, transactional,
observability, and identity complexity before requirements and loads are known.

## Decision

Build M1 as one deployable modular monolith with explicit internal modules and
versioned interfaces for policy, workflow, provider, connector, tenancy, simulation,
and evidence. Database transactions and the outbox enforce consistency. Workers may
be separate processes but use the same release artifact and domain contracts.

## Consequences

- Lower M1 operational and transactional complexity.
- Modules must be independently testable and dependency direction must be enforced.
- A module cannot use raw database tables owned by another module without an
  approved interface/migration arrangement.
- Scaling is at process level initially; measured bottlenecks, not preference, must
  justify extraction.
- This does not authorize shared mutable global state or a monolithic database owner.

## Review trigger

Reconsider service extraction when measured reliability/capacity, team ownership,
security, or deployment cadence exceeds documented modular-monolith limits.
