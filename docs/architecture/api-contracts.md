# API contracts

Status: Phase 0 target contract; endpoints and schemas are not implemented or frozen.

## Common protocol

- JSON over HTTPS. `Authorization: Bearer <access-token>` is required except for
  unauthenticated health probes.
- Tenant authority comes from authenticated membership and a validated
  `X-Tenant-Id` selector; the header alone never establishes authority.
- `X-Correlation-Id` is accepted, normalized, and echoed; the server generates one
  when absent.
- Mutations require `Idempotency-Key`. Scope, tenant, actor, method, path, and
  canonical request digest bind a key. The first result is replayed for a duplicate;
  reuse with different content returns `409`.
- Concurrent updates use `ETag` and `If-Match`. List responses use opaque cursor
  pagination and stable filtering.
- Errors are RFC 9457 `application/problem+json`, with `type`, `title`, `status`,
  `detail`, `instance`, `code`, and `correlationId`. Problems never expose SQL,
  secrets, stack traces, raw prompts, or existence of another tenant's resource.
- The initial target prefix is `/api/v1`. Breaking changes require a new major
  prefix; optional additive fields are backward compatible.

## Server-side target rule

Execution APIs receive semantic intent, not provider endpoints, connector
implementations, model IDs, credentials, URLs, or raw target identities. The server
resolves an immutable target binding from trusted connector configuration, discovery,
tenant policy, requested capability, and the server-side selector. A caller may supply
an opaque previously returned target *reference* only where the endpoint schema
explicitly supports it; it remains a hint, not authority, and is revalidated.

Unknown target fields are rejected rather than ignored. Ambiguous, unavailable,
unauthorized, drifted, or unsupported selections produce `400`, `403`, `409`, or
`422` under the error taxonomy below. The resolved `target_id`, selector/config
revision, operation, canonical parameters, and credential binding are recorded for
policy, audit, approval, action, and verification.

## M1 endpoint families

The paths below are HLD-level target families, not proof of an implemented route or
an approved OpenAPI document.

| Family / method and path | M1 purpose | Contract notes |
|---|---|---|
| Identity: `GET /api/v1/tenants`, `GET /api/v1/me` | Enumerate authorized tenants and current actor roles | Never list unowned memberships |
| Projects: `GET/POST /api/v1/projects`, `GET/PATCH /api/v1/projects/{projectId}` | M1 project scope and state | Create/update require idempotency key and ETag where applicable |
| Connectors: `GET/POST /api/v1/connectors`, `GET/PATCH/DELETE /api/v1/connectors/{connectorId}`, `POST .../test` | Register, configure, disable, and test an approved connector type | Secret references only; no arbitrary transport executable/URL |
| Discovery: `POST /api/v1/connectors/{connectorId}/discover`, `GET /api/v1/discovery-runs/{runId}`, `GET .../manifest` | Start and observe bounded protocol discovery; obtain versioned manifest | Async, server-owned initiation; payload and timeout limits |
| Targets: `GET /api/v1/connectors/{connectorId}/targets`, `GET /api/v1/targets/{targetId}`, `GET .../health` | List/read server-discovered, tenant-scoped targets and sanitized health | Target identity is connector/tenant/environment qualified |
| Capabilities: `GET /api/v1/capabilities`, `GET /api/v1/capability-manifests/{manifestId}`, `GET .../drift`, `POST .../classify` | Query typed tools/resources/prompts, immutable manifest, drift and classification | Schema/content hashes and source revision are returned |
| Graph: `GET /api/v1/graph/nodes`, `GET /api/v1/graph/nodes/{nodeId}`, `GET .../neighbors`, `POST /api/v1/graph/search` | Traverse tenant-scoped resources with evidence and confidence | Filter permission-aware at node/edge/evidence level |
| Agents: `GET /api/v1/agents`, `POST /api/v1/agents/build`, `POST /api/v1/agents/{agentId}/cards`, `POST /api/v1/agent-cards/{cardId}/evaluations`, `POST /api/v1/agent-delegations`, `POST /api/v1/agents/{agentId}/suspend` | Create and delegate within bounded simulation-only agent cards | M3 same-tenant A2A; external transport remains deferred |
| Conversations: `POST /api/v1/conversations`, `GET /api/v1/conversations/{conversationId}`, `POST .../messages`, `GET .../messages` | Record user/agent investigation conversation and bounded streaming cursor | Mode and origin accompany every message; stream events are typed and correlated |
| Investigations: `POST /api/v1/investigations`, `GET /api/v1/investigations/{investigationId}`, `POST .../plans` | Create root-cause/conversation plan with evidence links | Read-only evidence gathering in M1 |
| Actions: `POST /api/v1/actions`, `GET /api/v1/actions/{actionId}`, `POST .../cancel`, `GET .../attempts` | Propose and observe an exact simulated operation | Mutation requires operation, semantic request, and canonical parameters; target is server-resolved |
| Approvals: `POST /api/v1/approvals`, `GET /api/v1/approvals/{approvalId}`, `POST .../approve`, `POST .../reject` | Bind human decision to exact action/target/parameter hash | Any input change invalidates approval before execution |
| Workflow: `POST /api/v1/workflows`, `GET /api/v1/workflows/{workflowId}`, `POST .../execute`, `POST .../{executionId}/cancel` | Immutable definition plus observe/investigate/plan/simulate/approve/verify lifecycle | `mode` is mandatory; M1 effects are simulation-only |
| Simulation: `POST /api/v1/simulations`, `GET /api/v1/simulations/{simulationId}`, `GET .../effects` | Execute side-effect-free dry run and inspect predicted effects | Explicit SIMULATION provenance; never returns a live-success claim |
| Verification: `POST /api/v1/verifications`, `GET /api/v1/verifications/{verificationId}` | Independently compare expected and observed post-action state | Verification identity/evidence cannot be the actor's self-report |
| Dashboards: `GET/POST /api/v1/dashboards`, `GET /api/v1/dashboards/{dashboardId}`, `POST .../generate`, `GET /api/v1/dashboard-components` | Generate/read a declarative AutoDash from manifest and read-only synthetic data | Component allowlist; tenant/policy/data-binding checks |
| Audit: `GET /api/v1/audit-events`, `GET /api/v1/audit-events/{eventId}`, `GET /api/v1/resources/{type}/{resourceId}/audit-events` | Retrieve scoped append-only evidence | Export is read-only, paginated, filtered, and redacted |
| Operations: `GET /health/live`, `GET /health/ready` | Process and dependency readiness | Unauthenticated; no secrets or tenant details |

## Representative workflow request

```json
{
  "workflowDefinitionId": "uuid",
  "projectId": "uuid",
  "mode": "simulation",
  "intent": "investigate_high_cpu",
  "capability": "metrics.read",
  "parameters": {
    "threshold": 80
  }
}
```

The request does not contain target, endpoint, connector implementation, provider,
model, or credential fields. The server returns, for an accepted execution, the
selected target reference and policy/config revisions for subsequent inspection.
No field authorizes a live action in M1.

## Representative approval binding

Approval binds the canonical digest of operation, `target_id`, parameters, mode,
policy version, connector/config revision, and expiry. The approve endpoint rejects
an expired, already-used, tenant-mismatched, or changed binding. `409` is expected
when any bound field differs.

## RFC 9457 error catalog

| HTTP | `code` | Meaning / required behavior |
|---|---|---|
| 400 | `invalid_request` | Schema, unknown-field, selector-injection, or canonicalization failure |
| 401 | `unauthenticated` | Missing, invalid, expired token, or unavailable identity validation |
| 403 | `policy_denied` | Authenticated but role/capability/tenant/target policy denies |
| 404 | `not_found` | Resource absent or intentionally hidden across tenant boundary |
| 409 | `conflict` / `idempotency_conflict` / `approval_invalidated` | State/ETag, reused key, drift, or changed binding |
| 422 | `semantic_invalid` | Invalid graph, workflow, operation, capability, or unsupported target |
| 429 | `rate_limited` / `fan_out_limited` | Actor/tenant/provider budget or concurrency limit |
| 500 | `internal_error` | Sanitized unexpected failure |
| 503 | `unavailable` / `connector_unavailable` | Safe dependency/circuit-breaker failure |

## Contract acceptance obligations

Contract tests must cover every route family, RFC 9457 shape, tenant hiding,
pagination, idempotency replay/conflict, ETag conflict, approval binding, target
disambiguation, server-selector injection, per-target auth, single-target writes,
and fan-out limits. OpenAPI and event schemas will become authoritative only after a
reviewed snapshot. Unknown mutation fields are rejected; secret and policy-sensitive
fields are redacted. No M1 route implies live external writes.
