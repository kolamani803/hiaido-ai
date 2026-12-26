# Master requirements and acceptance tracker

Status: Phase 0 baseline. `Planned` means documented, not implemented. `Implemented`
requires passing automated acceptance evidence. Section 27 remains frozen until M1.

| ID | Requirement | Phase | Evidence / test | Owner | Status |
|---|---|---|---|---|---|
| P0-DOC-01 | Target architecture, ERD, and versioned API contracts | 0 | architecture docs | Architecture | Documented |
| P0-SEC-01 | Threat model and tenant-isolation design | 0 | security docs | Security | Documented |
| P0-ADR-01 | ADRs for module topology, RLS, simulation, selectors, hosting | 0 | ADR-0001–0005 | Architecture | Proposed |
| P0-UX-01 | Clickable four-screen architecture prototypes | 0 | prototypes; frontend test | UX | Implemented |
| P0-BLD-01 | Reproducible monorepo, lite profile, CI, tests | 0 | Makefile, compose, CI | Platform | Implemented |
| INT-01 | Protocol-neutral connector and capability contract | 2 | unknown MCP test | Integration | Planned |
| INT-02 | Streamable HTTP and isolated STDIO worker | 2 | protocol tests | Integration | Planned |
| INT-03 | Discovery of tools, resources, prompts, targets | M1/2 | synthetic and randomized discovery tests | Integration | Implemented M1 in-process |
| INT-04 | Classification, risk, manifest versioning, drift | M1/2 | drift/version database tests | Capability | Implemented M1 |
| INT-05 | Multi-target discovery and selector mapping | 2 | onboarding, ambiguity and auth-revision tests | Integration | Implemented post-M1 |
| INT-06 | Unknown MCP support without vendor-specific code | M1/2 | randomized source-name unit/integration tests | QA | Implemented in-process |
| GRAPH-01 | Tenant/connector/target-qualified resource identity | M1/3 | collision + signed-RLS PostgreSQL tests | Intelligence | Implemented M1 |
| GRAPH-02 | Relationships with provenance, confidence, evidence | M1/3 | traversal + evidence uniqueness tests | Intelligence | Implemented M1 |
| GRAPH-03 | Operational memory and permission-aware retrieval | 3 | memory tests | Intelligence | Planned |
| AGENT-01 | Agent factory from capability manifests | M1/4 | current-manifest/stale-binding tests | Agent | Implemented M1 |
| AGENT-02 | Governed read-only agent identity and capability allowlist | M1 | write/approval/simulation tests | Agent | Implemented M1 |
| AGENT-03 | A2A cards, delegation, evaluation, suspension | 4 | deterministic same-tenant A2A acceptance | Agent | Implemented post-M1 |
| ORCH-01 | Structured plans, scoped tool routing, evidence aggregation | M1/4 | investigation test | Orchestration | Implemented M1 |
| ORCH-02 | Target disambiguation, selector injection, fan-out limits | 2/7 | routing acceptance and target guard | Orchestration | Partial: routing and discovery limit |
| DASH-01 | Declarative schema and approved component registry | M1/5 | no-JS + schema-binding tests | Dashboard | Implemented M1 |
| DASH-02 | Generate a useful dashboard from manifest/data | M1/5 | target-resolved generated schema tests | Dashboard | Implemented M1 |
| OPS-01 | Observe-investigate-plan-simulate-approve-execute-verify | M1/6 | end-to-end PostgreSQL and browser evidence | Workflow | Implemented M1 |
| OPS-02 | Approval binding hash and invalidation on parameter change | M1/6 | mutation/self-approval/expiry tests | Policy | Implemented |
| OPS-03 | Simulation safety boundary against live connectors | M1/6 | adapter safety tests | Safety | Implemented |
| OPS-04 | Independent post-action verification | M1/6 | verifier + before/after metrics | Workflow | Implemented |
| TWIN-01 | Predicted impact compared with verified outcome | 6 | twin acceptance | Intelligence | Backlog |
| TRUST-01 | Verified-history promotion and immediate demotion | 6 | earned autonomy test | Agent | Backlog |
| VALUE-01 | Traceable baseline and proof-of-value ledger | 7 | ledger acceptance | Outcome | Backlog |
| TENANT-01 | Two tenants, basic authentication/RBAC | M1 | 33 unit/API tests; 6 RLS identity tests | Identity | Implemented |
| TENANT-02 | RLS and isolation across API/workers/cache/search/files | M1/7 | signed-context direct PostgreSQL tests | Security | Partial: database/API |
| AUDIT-01 | Tamper-evident audit for identity, discovery, policy, actions | M1 | hash-chain and append-only PostgreSQL test | Trust | Implemented foundation |
| POLICY-01 | Fail-closed deterministic policy at every sensitive boundary | M1 | JWT/RBAC/capability write-disable tests | Policy | Partial |
| UX-01 | Operations overview and Command Center journey | M1 | browser journey + screenshots | UX | Implemented M1 |
| UX-02 | WCAG 2.2 AA, loading/error/empty/denied states | M1 onward | state journey + accessibility contracts | UX | Partial: M4 contracts/browser states |
| NFR-01 | M1 API p95, discovery, dashboard and stream targets | M1/M5 | bounded concurrency + 100-request readiness budget | SRE | Partial: local readiness p95 |
| NFR-02 | Recovery without lost durable workflow state | M1/8 | restart, outbox atomicity, backup/restore | Platform | Implemented local rehearsal |
| SEC-01 | SSRF, egress, output limits, injection and secret controls | 2/8 | security suite | Security | Planned |
| RELEASE-01 | SBOM, scans, migration, rollback and deployment evidence | 8 | generated release evidence + CI scan | Release | Partial: SBOM/image gate; rollback pending |
| QUALITY-01 | Deterministic evaluation corpus and regression threshold | M4 | versioned corpus hash + runner | QA | Implemented post-M3 |
| RELIABILITY-01 | Durable audit/outbox, bounded retry, request concurrency and payload controls | M5 | outbox/retry/load/recovery tests | Platform | Implemented post-M4 |
| LIC-01 | Apache 2.0 notices, third-party and model terms review | 9 | legal review | Legal | Human gate |
| OPENAPI-01 | Build unseen OpenAPI connector; writes disabled | Post-M1 | API builder test | Integration | Frozen |
| POST-01 | Evidence-linked postmortem and approved communications | Post-M1 | postmortem test | Agent | Frozen |
| FINOPS-01 | Verified cost optimization through approval flow | Post-M1 | FinOps test | Outcome | Frozen |
| VULN-01 | CVE/config exposure traced to services | Post-M1 | vulnerability test | Security | Frozen |
| GAME-01 | Isolated scored game day with no live connector | Post-M1 | game-day test | Simulation | Frozen |
| AIR-01 | Sovereign no-egress investigation mode | Post-M1 | sovereign test | Platform | Frozen |
| MOBILE-01 | Strongly authenticated exact mobile approval | Post-M1 | mobile test | UX | Frozen |

## Mandatory acceptance tests

The complete executable index is `acceptance-test-tracker.md`. It covers unknown
MCP, drift, agent factory, A2A, AutoDash, graph, RCA, simulation safety, approval
binding, verification, tenant isolation, recovery, twin, earned autonomy, value
ledger, runbook compiler, change risk, skill packs, federated privacy, compliance
evidence, API connectors, postmortems, sovereign mode, FinOps, game day,
vulnerability impact, mobile approval, UI journeys, accessibility/performance,
role UI, and all multi-target routing cases.

## Change control

After M1 scope freeze, changes require an accepted ADR/change ID, security and
tenant-impact assessment, acceptance delta, owner approval, and phase status update.
