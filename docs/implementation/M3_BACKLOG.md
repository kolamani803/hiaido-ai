# M3 bounded A2A backlog

**Baseline:** post-M2 simulation extension
**Authorization:** Product owner instruction to continue development after M1

## Scope and exit rule

M3 introduces agent cards and same-tenant delegated reads without a live model,
network connector, or cross-tenant routing path. Cards bind one active agent
definition, exact capability/target pairs, and target authentication revisions.
Cards remain draft until deterministic evaluation passes and expire automatically.

| ID | Deliverable | Acceptance criteria | Status |
|---|---|---|---|
| M3-001 | Versioned agent cards | Card documents immutable active definitions, scope, hashes and expiry | Implemented |
| M3-002 | Deterministic card evaluation | Active, read-only, simulation-only, hash-valid, exact target bindings pass before publication | Implemented |
| M3-003 | Bounded delegation | Same-tenant, evaluated, unexpired card delegates only exact capability/target/input with idempotent result | Implemented |
| M3-004 | Suspension | Approver suspension deactivates agent and active cards; future direct/delegated calls fail closed | Implemented |
| M3-005 | Drift invalidation | Definition or target authentication revision change denies delegation | Implemented |
| M3-006 | Tenant isolation | Other tenant cannot discover or use a card and gets no delegated result | Implemented |
| M3-007 | Persistence/RLS | Cards, evaluations, delegations and suspensions use forced signed-tenant RLS | Implemented |

## Explicitly outside M3

External A2A transport, live remote agents, cross-tenant federation, model-to-model
delegation, asynchronous queues, fan-out delegation, autonomous permissions, and
production publication endpoints.
