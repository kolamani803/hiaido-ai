# ADR-0003: Simulation safety

- Status: Proposed (architecture sign-off pending)
- Date: 2026-12-25
- Supersedes: None

## Decision

Simulation is a first-class execution mode using an allow-listed, side-effect-free
target capability. It shares tenant, policy, validation, and audit boundaries but
cannot receive live side-effecting credentials, write to external systems, send
customer communications, or trigger asynchronous live work. It must be visually and
machine-readable as simulated in every response/evidence artifact.

## Consequences

- Adapters declare capabilities; the runtime rejects a simulation that lacks a
  provably safe route.
- Unknown behavior fails closed rather than “best effort.”
- Simulated results are estimates or traces, not evidence of external completion.
- Dual-run behavior is prohibited unless independently designed and approved.

## Acceptance

Fault injection proves that malformed configuration, connector failure, and
policy changes cannot fall through from simulation to live execution. Audit records
pin the mode and target capability.
