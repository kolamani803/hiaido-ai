# Acceptance-test tracker

All tests below are **defined but not executed**. Result evidence must be linked to an
immutable run. “Pass” is prohibited without execution artifacts.

Phase 0 meaning: every row is a defined acceptance contract. `Defined / Not executed`
means no implementation, automation, run, pass, failure, or waiver is claimed.
`M1` and `Post-M1` identify required delivery phase, not present completion.

| Test ID | Verifies | Expected result | Priority/gate | Status |
|---|---|---|---|---|
| AT-ARCH-01 | Module boundaries/dependency rules | No prohibited module dependency; interfaces are testable | M1 build | Not implemented |
| AT-ARCH-02 | Transaction/outbox/idempotent worker | Source and event atomic; redelivery causes one business effect | M1 | Not implemented |
| AT-API-01 | API contract and problem schema | OpenAPI/conformance tests cover all M1 routes/errors | M1 | Not implemented |
| AT-API-02 | Version compatibility | Additive fixtures remain accepted; breaking changes gated | M1 | Not implemented |
| AT-API-03 | Idempotency and optimistic concurrency | Replays return original result; conflicting reuse fails 409 | M1 | Not implemented |
| AT-DATA-01 | Constraints/migration/RLS integrity | Clean/upgrade migration and integrity tests pass | M1 | Not implemented |
| AT-AUTH-01 | OIDC/JWT and membership | Invalid issuer/audience/signature/expiry/membership denied | M1 security | Not implemented |
| AT-SEC-01 | Cross-tenant direct/IDOR request | Other tenant resource returns hidden 404/no details | M1 security | Not implemented |
| AT-SEC-02 | RLS/database role behavior | Missing/wrong/malformed tenant yields no rows; no bypass role in app | M1 security | Not implemented |
| AT-SEC-03 | Pool, job, cache, event and export isolation | No context bleed or cross-tenant artifact | M1 security | Not implemented |
| AT-SEC-04 | Target-selector injection | Client provider/model/URL/credential attempts rejected; only approved binding used | M1 security | Not implemented |
| AT-SEC-05 | Simulation side-effect safety | All simulated/faulted paths cannot hit live writes/credentials/events | M1 launch | Not implemented |
| AT-SEC-06 | Security gate | Required scans and reviews complete; blockers disposed | M1 launch | Not run |
| AT-TGT-01 | Policy-aware target resolution | Correct tenant/capability/policy target; deny on ambiguity/change | M1 | Not implemented |
| AT-WFL-01 | Immutable versioned workflow | Old execution retains exact definition; invalid graph rejected 422 | M1 | Not implemented |
| AT-WFL-02 | Workflow lifecycle/restart | Persisted approval and verified workflow survive API restart and idempotent readback | M1 | Passed locally; release evidence pending |
| AT-WFL-03 | Correlation and end-to-end trace | One correlation connects request, steps, events, provider calls | M1 | Not implemented |
| AT-POL-01 | Policy enforcement at effects | Start and re-check denial stop side effects with audit evidence | M1 | Not implemented |
| AT-MOD-01 | Provider normalization | Typed timeout/error/rate-limit/results for approved provider fixtures | M1 | Not implemented |
| AT-MOD-02 | Budget and concurrency enforcement | Limits fail safe across concurrent calls | M1 | Not implemented |
| AT-AUD-01 | Audit completeness/tamper path | Required security/business events append-only and correlated | M1 | Not implemented |
| AT-AUD-02 | Audit redaction | Secrets/prompts prohibited by policy absent from logs/exports | M1 | Not implemented |
| AT-AUD-03 | Invocation provenance | Policy, target/model/config, usage, timing, outcome captured | M1 | Not implemented |
| AT-QUAL-01 | Evaluation regression | M4 synthetic A2A corpus passes with zero failures and a bound SHA-256 | M4 | Passed locally; broader quality corpus pending |
| AT-QUAL-02 | Simulation provenance | Every output marked simulated and excludes live-success claims | M1 | Not implemented |
| AT-OPS-01 | Observability/diagnostics | Required RED/tenant-safe signals and no secret leakage | M1 | Not implemented |
| AT-OPS-02 | Recovery rehearsal | Replay and API restart preserve exact approval and terminal workflow state; operational rollback remains pending | M1 launch | Partially passed locally |
| AT-REL-01 | Reproducible release evidence | Source, lockfiles, digest, SBOM, tests and approvals match | M1 release | Not run |

## Mandatory section 17.2 acceptance index

These entries are the mandatory executable index referenced by
`MASTER_TRACKER.md`. Each maps to one named acceptance in section 17.2; IDs remain
stable when detailed test procedures are implemented.

| Test ID | Mandatory acceptance | Required observable result | Phase | Phase 0 status |
|---|---|---|---|---|
| AT-17-01 | Unknown MCP | A previously unseen compatible MCP server is discovered into a useful manifest without vendor-specific frontend or agent code | M1 | Defined / Not executed |
| AT-17-02 | Drift | Changed/removed/added MCP capabilities produce an immutable, classified drift record and invalidate affected bindings | M1 | Defined / Not executed |
| AT-17-03 | Agent factory | Approved manifest/policy creates a bounded agent whose identity and capability allowlist cannot exceed the inputs | M1 | Defined / Not executed |
| AT-17-04 | A2A | Same-tenant cards, evaluation, delegation and suspension fail closed across scope, target, auth revision and definition drift | Post-M1 | Passed locally |
| AT-17-05 | AutoDash | Approved manifest/data generates a useful declarative dashboard using registered components and tenant-safe bindings | M1 | Defined / Not executed |
| AT-17-06 | Graph | Tenant/connector/target-qualified nodes and edges traverse with immutable provenance, confidence and evidence filters | M1 | Defined / Not executed |
| AT-17-07 | RCA | Investigation separates observed facts, hypotheses, causal confidence and evidence; recommendation is traceable | M1 | Defined / Not executed |
| AT-17-08 | Simulation safety | Every simulated/faulted path proves zero live connector writes, notifications, events and credential access | M1 | Defined / Not executed |
| AT-17-09 | Approval binding | Approval is valid only for the exact operation, resolved target, canonical parameters, revisions and expiry hash | M1 | Defined / Not executed |
| AT-17-10 | Independent verification | A separately controlled observer confirms/negates post-action state; agent self-report is insufficient | M1 | Defined / Not executed |
| AT-17-11 | Tenant isolation | Two tenants cannot cross API, RLS, worker, queue, cache, search, file, graph, delegation or dashboard boundaries | M1 | Defined / Not executed |
| AT-17-12 | Recovery | Durable approval and workflow state recover after API restart without duplicate effects or lost state | M1 | Passed locally; outbox/graph restart pending |
| AT-17-13 | Digital twin | Predicted impact is retained separately and compared with independently verified outcome, uncertainty visible | Post-M1 | Defined / Not executed |
| AT-17-14 | Earned autonomy | Verified history alone can promote a time/scope-bounded tier; adverse evidence or policy change immediately demotes it | Post-M1 | Defined / Not executed |
| AT-17-15 | Value ledger | Baseline, calculation, observation, evidence and uncertainty produce a traceable, immutable value entry | Post-M1 | Defined / Not executed |
| AT-17-16 | Runbook compiler | Approved operational evidence compiles to a versioned runbook; each step links source evidence and remains policy-bound | Post-M1 | Defined / Not executed |
| AT-17-17 | Change risk | Requested change produces target-scoped blast radius/risk from versioned graph and policy evidence with limitations | Post-M1 | Defined / Not executed |
| AT-17-18 | Skill pack | Skill installation validates verified source, compatibility, least privilege, tenant scope, evaluation and rollback | Post-M1 | Defined / Not executed |
| AT-17-19 | Federated privacy | Federated queries apply approved policy/transforms and prove prohibited raw data did not leave its source boundary | Post-M1 | Defined / Not executed |
| AT-17-20 | Compliance evidence | Control mapping links immutable, reviewable evidence to exact source/config/time; missing evidence is not synthesized | Post-M1 | Defined / Not executed |
| AT-17-21 | API connector builder | Unseen OpenAPI generates a connector draft and manifest with classified operations; writes remain disabled until review | Post-M1 | Defined / Not executed |
| AT-17-22 | Postmortem and communications | Facts, timeline and claims link to evidence; only approved, versioned communication can be published | Post-M1 | Defined / Not executed |
| AT-17-23 | Sovereign mode | An approved no-egress investigation keeps network, model, connector and child-job activity within the sovereign boundary | Post-M1 | Defined / Not executed |
| AT-17-24 | FinOps | A cost baseline and optimization recommendation traverse approval and independent savings verification | Post-M1 | Defined / Not executed |
| AT-17-25 | Game-day isolation | Scored exercise uses synthetic targets and proves no live connector, production tenant, or write path was reachable | Post-M1 | Defined / Not executed |
| AT-17-26 | Vulnerability impact | CVE/config exposure traces to tenant-scoped graph assets, affected services, evidence, risk and remediation | Post-M1 | Defined / Not executed |
| AT-17-27 | Mobile approval | Strongly authenticated mobile approval binds the exact hash/scope and resists replay, expired session and changed input | Post-M1 | Defined / Not executed |
| AT-17-28 | UI journeys | Command Center and approval journeys include loading, ready, empty, denied and error states | M1/M4 | Passed locally |
| AT-17-29 | UI accessibility and performance | Representative pages pass executable document, label, focus and reduced-motion contracts; performance budgets remain pending | M1/M4 | Partially passed locally |
| AT-17-30 | Role UI | Each supported role sees only authorized navigation, actions, tenant resources and redacted evidence; direct URL is safe | M1 | Defined / Not executed |
| AT-17-31 | Multi-target onboarding | Multiple discovered targets are onboarded with connector/target identity and independent auth revision safely persisted | Post-M1 | Passed locally |
| AT-17-32 | Target disambiguation | Ambiguous equal-class targets stop for explicit `target_id`; server-validated target membership selects the resource | Post-M1 | Passed locally |
| AT-17-33 | Single-target writes | A write resolves one ready target and target/auth revisions are bound through approval | M1/post-M1 | Passed locally |
| AT-17-34 | Selector injection | Provider, URL, model, connector, target and credential fields from clients/models are rejected or treated as untrusted hints | M1 | Defined / Not executed |
| AT-17-35 | Per-target authentication | Each selected target persists its own safe credential reference and monotonic auth revision; references are not returned | M1/post-M1 | Passed locally for simulation scope |
| AT-17-36 | Fan-out limits | Discovery rejects duplicate target keys and more than 100 targets; execution concurrency remains deferred | Post-M1 | Partially passed locally |
| AT-OPS-03 | Resilience and recovery rehearsal | Outbox and audit commit atomically; bounded retry/dead letter, request limits, latency and synthetic backup/restore pass | M5 | Passed locally |

## Test ownership and evidence

Security tests cannot be self-waived by the implementer. QA owns result aggregation;
the domain owner owns remediation. A failed required test blocks release. Evidence
must state build revision, environment, dataset/version, start/end time, result, and
known omissions.
