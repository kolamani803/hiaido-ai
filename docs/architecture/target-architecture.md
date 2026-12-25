# Target architecture

| Metadata | Value |
|---|---|
| Status | Phase 0 proposal; unimplemented |
| Sources | Master Build Specification v1.5; Architecture/Design Pack v1.0 |
| Approval | Pending architecture-sign-off gate |

## System boundary

Enterprise AI OS is an enterprise control plane and governed execution platform for
AI-assisted workflows. It owns identity context, tenant policy, workflow orchestration,
audit evidence, configuration, and provider abstraction. It does not own upstream
identity providers, external model weights, or customer line-of-business systems.

## M1 logical architecture

```text
Enterprise IdP / approved client
          |
      HTTPS + JWT
          v
 API + authorization boundary
          |
    +-----+-------------------+
    | Modular monolith        |
    |  identity/tenant        |
    |  policy + authorization |
    |  workflow + simulation  |
    |  model gateway          |
    |  audit/evidence         |
    +-----+-------------------+
          |
   PostgreSQL (tenant RLS) -- outbox --> workers
          |
 approved provider adapters / connectors
```

The deployable is intentionally a modular monolith for M1. Module boundaries are
logical package boundaries, not independent services. The database is the system of
record; background workers run the same trusted code and policy contracts.

## Modules and responsibilities

| Module | Responsibility | Explicitly out of scope for M1 |
|---|---|---|
| Identity | Validate trusted issuer tokens; map actors and tenant membership | Password storage or IdP management |
| Tenancy | Resolve tenant context; enforce tenant-scoped transactions | Cross-tenant administration |
| Policy | Evaluate action, data, provider, and workflow policies | General-purpose user-authored DSL |
| Workflow | Persist and advance bounded workflow executions | Arbitrary server-side code |
| Model gateway | Normalize approved model requests and responses | Marketplace or unvetted providers |
| Simulation | Execute side-effect-free dry runs using injectable targets | Treating simulations as real runs |
| Evidence | Append-only audit and evaluation records | Regulatory certification |
| Connector | Typed external integrations behind allow-listed adapters | Generic unrestricted HTTP proxy |

## Trust and data flow

1. The client authenticates through the enterprise IdP and sends an access token.
2. The API authenticates the token, resolves tenant membership, and creates an
   immutable request context.
3. PostgreSQL session context is set from trusted server values only. Row-level
   security (RLS) is defense in depth for every tenant-owned relation.
4. Policy is evaluated before a workflow starts and again at side-effecting steps.
5. Writes and outbox events share a transaction. Workers claim work safely and
   reapply tenant and policy checks.
6. Provider responses are normalized, redacted where required, and recorded with
   provenance and usage.

## Availability, scale, and consistency

- Target M1 scale, SLO, and provider concurrency limits are **estimated/TBD** pending
  capacity testing; no production capacity is claimed.
- Tenant business records use PostgreSQL transaction semantics. Outbox delivery is
  at-least-once, so consumers must be idempotent.
- Synchronous requests have bounded timeouts. Long operations are persisted jobs.
- A single-region design is the M1 working assumption; disaster recovery topology
  is deferred with hosting.

## Extension seams

Provider adapters and connectors consume versioned internal interfaces. Model
selection is configuration-driven and injected, never derived from raw client
input. New modules must not bypass the policy, tenancy, audit, or outbox boundaries.
Service extraction is possible later only after observable module boundaries and
operational need are demonstrated.

## Architecture-sign-off gate

M1 implementation is blocked until the following are recorded as approved:

1. module boundaries and ownership,
2. tenant RLS model and privileged access path,
3. authoritative API/error/version contracts,
4. simulation and target-selector injection safety properties,
5. threat model disposition and launch risks,
6. M1 scope and acceptance tests.

Sign-off is recorded in `../implementation/PHASE_STATUS.md`; silence or an
unresolved critical decision is not approval.
