# Logical entity-relationship design

Status: Phase 0 target data model; no schema or migration has been implemented.
This inventory covers the minimum domains required by specification section 14,
the simulation/provenance obligations in section 23.10, and the extension domains
in section 27.9. Exact columns, constraints, and migration order remain implementation
design work.

## Phase legend and invariants

- **M1**: required by the M1 vertical slice and therefore a candidate migration.
- **Later**: reserved model for post-M1; no M1 table or compatibility promise is
  implied.
- Every tenant-owned row has a non-null `tenant_id`. Composite keys/foreign keys
  prevent cross-tenant references.
- `tenant_id` is always derived from trusted server context, enforced by PostgreSQL
  RLS, and never accepted as proof of ownership from a request body.
- An execution/action may contain only a server-resolved `target_id`; client-supplied
  target, provider, URL, model, credential, and connector implementation values are
  not accepted as authoritative.
- Durable facts, discoveries, graph nodes/edges, evaluations, actions, approvals,
  simulations, verifications, audit, and outcome records carry immutable provenance:
  source, source revision/run, actor or system identity, policy version, correlation
  ID, and collection/execution time.
- Live, simulated, replayed, predicted, observed, and user-authored values use an
  explicit mode/origin and cannot be conflated.

## M1 logical relationships

```mermaid
erDiagram
  TENANT ||--o{ TENANT_MEMBERSHIP : has
  ACTOR ||--o{ TENANT_MEMBERSHIP : joins
  TENANT ||--o{ PROJECT : owns
  PROJECT ||--o{ CONNECTOR : contains
  CONNECTOR ||--o{ DISCOVERY_RUN : discovers
  DISCOVERY_RUN ||--o{ CAPABILITY_MANIFEST : produces
  CAPABILITY_MANIFEST ||--o{ CAPABILITY : declares
  CONNECTOR ||--o{ TARGET : exposes
  CAPABILITY ||--o{ TARGET_CAPABILITY : supports
  TARGET ||--o{ TARGET_CAPABILITY : supports
  TENANT ||--o{ GRAPH_NODE : owns
  GRAPH_NODE }o--o{ GRAPH_EDGE : relates
  CAPABILITY_MANIFEST ||--o{ GRAPH_NODE : materializes
  TENANT ||--o{ AGENT : owns
  AGENT ||--o{ AGENT_CAPABILITY : allows
  TENANT ||--o{ CONVERSATION : owns
  CONVERSATION ||--o{ CONVERSATION_MESSAGE : contains
  CONVERSATION ||--o{ INVESTIGATION_PLAN : creates
  INVESTIGATION_PLAN ||--o{ PLAN_STEP : contains
  TENANT ||--o{ WORKFLOW_DEFINITION : owns
  WORKFLOW_DEFINITION ||--o{ WORKFLOW_EXECUTION : starts
  WORKFLOW_EXECUTION ||--o{ EXECUTION_STEP : contains
  EXECUTION_STEP ||--o{ ACTION_REQUEST : requests
  ACTION_REQUEST ||--o{ APPROVAL_DECISION : binds
  EXECUTION_STEP ||--o{ SIMULATION_RESULT : predicts
  ACTION_REQUEST ||--o{ VERIFICATION_RESULT : verifies
  TENANT ||--o{ DASHBOARD_DEFINITION : owns
  DASHBOARD_DEFINITION ||--o{ DASHBOARD_WIDGET : contains
  TENANT ||--o{ AUDIT_EVENT : records
  TENANT ||--o{ OUTBOX_EVENT : emits
```

## M1 minimum table domains

| Domain / phase | Target table | Essential fields (non-exhaustive) | Integrity and provenance |
|---|---|---|---|
| Identity / **M1** | `tenant` | `id`, name, status | Global root; deletion/export policy required |
| Identity / **M1** | `actor`, `tenant_membership`, `role_binding` | issuer, subject, tenant, actor, roles/scopes, state | Actor and membership uniqueness; RLS membership is authoritative |
| Project / **M1** | `project` | tenant, owner, name, status | Tenant-unique name; all child FKs are tenant-qualified |
| Connector / **M1** | `connector`, `connector_revision`, `connector_secret_ref` | tenant, protocol, lifecycle state, config hash, secret reference | Raw secrets never stored; immutable revision and author provenance |
| Discovery / **M1** | `discovery_run`, `protocol_session` | connector revision, target, status, started/finished, protocol revision | Server-initiated; bounded payloads; no cross-tenant targets |
| Capability / **M1** | `capability_manifest`, `capability`, `capability_classification` | tools/resources/prompts, schema hashes, risk, version, drift basis | Content-addressed/immutable manifest with producer/run provenance |
| Target / **M1** | `target`, `target_binding`, `target_capability`, `target_auth_binding` | connector, environment, display identity, allowed operations, selector/config revision, auth reference | Server-generated allow-listed IDs; per-target auth; no client endpoint/model override |
| Health / **M1** | `connector_health_snapshot` | connector/target, state, latency, checked time, sanitized error | Fact provenance; tenant-isolated retention |
| Drift / **M1** | `capability_drift` | old/new manifest, path, severity, detected time, disposition | Immutable comparison evidence |
| Graph / **M1** | `graph_node`, `graph_edge`, `graph_evidence` | qualified resource/target identity, type, relation, confidence | Node and edge evidence retain discovery provenance; permission-aware traversal |
| Agent / **M1** | `agent`, `agent_revision`, `agent_capability`, `agent_identity` | manifest/policy versions, bounded role, allowlist, suspension | Factory output is derived; capability subset cannot exceed manifest/policy |
| Conversation / **M1** | `conversation`, `conversation_message`, `conversation_attachment` | actor, channel, origin, content/ref, correlation | Prompt/response retention policy; origin distinguishes human/agent/system |
| Orchestration / **M1** | `investigation_plan`, `plan_step`, `evidence_reference` | objective, state, tool route, target binding, result/failure | Plan and step are auditable; target is server-resolved |
| Workflow / **M1** | `workflow_definition`, `workflow_execution`, `execution_step` | tenant/project, immutable versions, mode, policy/config snapshot, status, idempotency key | Definition/execution versions and causal provenance are pinned |
| Action / **M1** | `action_request`, `action_attempt` | operation, target, canonical parameters, approval/binding hash, state | Exact target/parameters are hashed and cannot change after binding |
| Approval / **M1** | `approval_request`, `approval_decision` | approver, role, exact scope, rationale, expires, binding hash, state | Tenant-scoped; decision is invalid if bound input hash changes |
| Simulation / **M1** | `simulation_run`, `simulation_result`, `simulation_effect` | execution/action, target capability, predicted effects, warnings, mode | Section 23.10: explicit simulation mode, side-effect-free capability, no live credential or event; provenance required |
| Verification / **M1** | `verification_request`, `verification_result` | independent observer, expected/observed state, evidence, pass/fail | Cannot inherit agent self-report as verification proof |
| Dashboard / **M1** | `dashboard_definition`, `dashboard_widget`, `dashboard_binding` | declarative schema, component key, data query/reference, role | Generated definition pins manifest/data provenance and tenant scope |
| Audit / **M1** | `audit_event`, `policy_decision`, `invocation_record` | identity, action, resource, target, result, policy, request/correlation IDs | Append-only application path; sensitive fields redacted |
| Jobs / **M1** | `outbox_event`, `job_attempt`, `dead_letter_record` | aggregate/event type, idempotency key, tenant, attempts, result | Atomic with source transaction; idempotent consumers |
| Evaluation / **M1** | `evaluation_run`, `evaluation_result` | suite/dataset/config hashes, metric, threshold, artifact | Never labels synthetic/simulation evidence as production proof |

## Later-phase domains from section 27.9 and derived extensions

These are deliberately separate from M1 migrations and acceptance evidence.

| Domain / phase | Reserved table family | Invariant / purpose |
|---|---|---|
| RCA / **Later** | `rca_investigation`, `causal_finding`, `timeline_event` | Evidence-linked hypotheses separated from verified facts |
| A2A / **Later** | `a2a_card`, `delegation_request`, `delegation_result`, `agent_suspension` | Strong target/tenant/policy qualification and delegation limits |
| Digital twin / **Later** | `twin_model`, `twin_snapshot`, `impact_prediction`, `outcome_comparison` | Predicted versus observed outcome stays explicit |
| Earned autonomy / **Later** | `autonomy_tier`, `autonomy_evidence`, `autonomy_decision` | Verified-history promotion and immediate demotion with expiry |
| Value / **Later** | `value_baseline`, `value_observation`, `value_ledger_entry` | Baseline, calculation, provenance, and uncertainty are immutable |
| Runbooks / **Later** | `runbook_draft`, `runbook_revision`, `compiled_runbook_step` | Compiled output remains evidence-linked and approval-bound |
| Change risk / **Later** | `change_risk_assessment`, `risk_factor_evidence`, `blast_radius_snapshot` | Risk and affected targets retain graph/provenance versions |
| Skills / **Later** | `skill_pack`, `skill_revision`, `skill_installation`, `skill_evaluation` | Signed/verified source, tenant scope, least privilege, compatibility |
| Federated privacy / **Later** | `federation_rule`, `privacy_transform`, `federated_query`, `federated_result` | Raw data stays at source when policy requires; transformed outputs carry lineage |
| Compliance / **Later** | `control`, `control_mapping`, `compliance_evidence`, `attestation` | Evidence is immutable and scoped; absence cannot be synthesized |
| API connectors / **Later** | `openapi_connector_draft`, `operation_classification`, `connector_publish` | Writes disabled until review; no arbitrary URL/credential injection |
| Communications / **Later** | `postmortem`, `communication_draft`, `communication_approval` | Facts/evidence are linked; approved external copy is versioned |
| Sovereign / **Later** | `sovereign_policy`, `sovereign_job`, `egress_record` | No-egress policy and proof apply to all child work |
| FinOps / **Later** | `cost_baseline`, `cost_signal`, `optimization_action`, `savings_verification` | Measured baseline and verified savings, not estimated-only claims |
| Game day / **Later** | `exercise`, `exercise_target`, `score`, `isolation_proof` | Never binds to a live connector; target and outcome are synthetic |
| Vulnerability / **Later** | `vulnerability`, `asset_exposure`, `remediation_action`, `impact_evidence` | CVE/config exposure links to exact graph resources and evidence |
| Mobile / **Later** | `approval_device`, `mobile_approval_challenge`, `approval_attestation` | Strong auth and exact-bound approval; device is not tenant authority |

## Relational and RLS rules

For each tenant-owned table, `ENABLE ROW LEVEL SECURITY` and a forcing policy enforce
the trusted `app.current_tenant` value. The application role has no bypass. A
separate migration/maintenance role is not available to request or worker identities.
Global protocol catalogs or control-plane definitions are explicitly classified as
global and exposed to tenants only through policy-filtered views.

M1 and later migrations must use tenant-qualified unique constraints and foreign
keys. Queues, search indexes, files, caches, exports, graph traversals, provider
results, telemetry, and evaluation artifacts repeat the same tenant boundary. A
missing/malformed tenant context fails closed. See
[`../security/tenant-isolation.md`](../security/tenant-isolation.md).
