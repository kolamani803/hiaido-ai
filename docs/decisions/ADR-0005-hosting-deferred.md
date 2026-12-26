# ADR-0005: Hosting decision deferred

- Status: Accepted for public simulation preview only
- Date: 2026-12-25
- Supersedes: None

## Decision

Phase 0 does not select a cloud, managed platform, region, topology, infrastructure
language, or disaster-recovery tier. Implementation must remain deployable through
container/managed PostgreSQL conventions while hosting-specific security, cost,
compliance, and residency requirements are gathered.

The conditional M1 public demonstration uses Render as a reversible preview host.
This accepts no production hosting decision: the preview is simulation-only,
ephemeral, region-limited, and must not receive customer data or live credentials.

## Rationale

No deployment constraints or SLOs sufficient for a defensible hosting decision are
established. Premature selection would create unsupported claims and unnecessary
coupling.

## Consequences

- IaC, deployment diagrams, regions, RTO/RPO, and production runbook procedures are
  placeholders, not evidence.
- Local/CI contract testing may use a production-compatible PostgreSQL feature set.
- Architecture sign-off must include hosting decision prerequisites, not an
  assumed vendor.
- A separate ADR is required before any environment beyond development is created.
- Render Blueprint `render.yaml` defines the public demonstration environment and
  does not authorize a production deployment.
