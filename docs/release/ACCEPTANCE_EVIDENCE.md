# M1 acceptance and release evidence index

Status: Conditional M1 engineering evidence exists; no M1 release candidate or
production evidence exists. Formal Gate 1 and release ownership remain open.

## Candidate identity

| Field | Value |
|---|---|
| Release | TBD |
| Source revision | TBD |
| Build/container digest(s) | TBD |
| Lockfile/dependency manifest hashes | TBD |
| Configuration digest | TBD |
| Database migration revision | TBD |
| Build start/end (UTC) | TBD |
| Builder identity/version | TBD |
| Approval record | TBD |

## Required evidence

| Evidence ID | Artifact | Generator / version | Revision / immutable URI | Result | Owner |
|---|---|---|---|---|---|
| EV-BLD-01 | Reproducible build log and digest comparison | TBD | – | Not run | Release |
| EV-SBOM-01 | SBOM and component license report | TBD | – | Not run | Security |
| EV-SCAN-01 | SAST/dependency/secret/image scan bundle | TBD | – | Not run | Security |
| EV-TEST-01 | Unit/integration/contract test reports | TBD | – | Not run | QA |
| EV-SEC-01 | Isolation, injection, simulation and auth suite | TBD | – | Not run | Security |
| EV-QUAL-01 | Evaluation regression report and corpus hash | TBD | – | Not run | QA |
| EV-DATA-01 | Fresh/upgrade migration test | TBD | – | Not run | Data |
| EV-API-01 | OpenAPI snapshot and compatibility diff | TBD | – | Not run | API |
| EV-OPS-01 | Recovery/rollback rehearsal record | TBD | – | Not run | SRE |
| EV-APP-01 | G1–G4 approvals and risk exceptions | Manual | – | Pending | Owners |
| EV-HASH-01 | SHA-256 manifest over all artifacts | TBD | – | Not run | Release |

## Phase 0 executed checks (2026-12-25)

| Check | Result | Scope |
|---|---|---|
| Python unit tests | Passed: 3 tests | Phase 0 simulation-scope guard |
| Node prototype test | Passed: 1 test | Prototype index and simulation label |
| Ruff lint and format | Passed | Python and tests |
| mypy strict | Passed, 4 source files | `services/api/src`, `packages/security-common/src` |
| Bandit | Passed, no findings | `services`, `packages` |
| `pip-audit --local` | Passed after upgrading pytest to 9.0.3 | Current uv environment |
| Prototype link check | Passed: 5 HTML pages and all local links | `prototypes/` |
| JavaScript syntax | Passed | `prototypes/assets/app.js` |
| Docker Compose startup | Passed: postgres, valkey, mailpit and opa started | Lite profile |

These checks establish only that the Phase 0 scaffold is internally runnable. They
do not satisfy M1 or production acceptance criteria.

## M1 foundation evidence (conditional Gate 1)

| Check | Result |
|---|---|
| JWT and required claims | Passed: missing `exp`, issuer, audience, subject and expired tokens rejected |
| Tenant/RBAC routing | Passed: token role claims ignored; database memberships required |
| Signed RLS context | Passed: runtime role cannot forge or select another tenant |
| PostgreSQL migrations/seed | Passed: clean `make seed-db` using local lite stack |
| Tenant/RLS audit suite | Passed: 10 PostgreSQL integration tests |
| Append-only audit | Passed: hash chain verified; update permission denied |
| Unknown randomized discovery | Passed: opaque names classified from schema/annotations |
| Capability drift | Passed: changed fingerprint/version persisted |
| Write safety | Passed: discovered writes default disabled and review cannot enable them |
| Locked Python/dependency suite | Passed: 33 tests, strict mypy, Ruff, Bandit, pip-audit |
| Frontend baseline | Passed: one Node test |

## M1 backend vertical-slice evidence

| Check | Result |
|---|---|
| Graph | Passed: 5 target-scoped resources, collision-safe identity, evidenced depth-limited traversal |
| Agent | Passed: read-only approved allowlist, current-manifest drift checks, deterministic execution and output-schema validation |
| Dashboard | Passed: declarative panels, target resolution, no custom JavaScript, no invented fields |
| Investigation | Passed: structured plan, evidence, observations/hypotheses/recommendation, unavailable/conflict reporting |
| Approval | Passed: exact actor/target/params/hash binding, self-approval and mutation denial, expiry |
| Simulation workflow | Passed: live connector rejection, before/after capture, independent verifier and idempotent terminal states |
| End-to-end database | Passed: 15 PostgreSQL integration tests |
| Locked suite | Passed: 48 Python tests (15 DB tests skipped without opt-in), one frontend test, Ruff, mypy, schema/migration upgrade |

| UI journey | Passed manually: authenticated investigation, proposal, separate approver, exact binding, simulation execution and verified result; [investigation screenshot](screenshots/m1-investigation.png), [verified approval screenshot](screenshots/m1-approval-verified.png) |
| UI contract | Passed: two Node tests verify simulation labels, masked development tokens, exact approval binding and simulation-only result |
| Recovery | Passed: PostgreSQL test restarts the API while approval is pending, reloads the exact binding, decides, and verifies durable terminal state |
| Locked final suite | Passed locally: 33 unit/API, 16 PostgreSQL integration and 2 Node UI tests; Ruff, strict mypy, Bandit and `pip-audit` passed |

**Remaining M1 release blockers:** named Architecture/Security approval, source and
artifact hashes, immutable release evidence, full empty/error/denied/accessibility
coverage, operational rollback rehearsal, and an independent security acceptance
review. The local M1 journey is implemented, but it is not production release
authorization.

## Release gate rules

- The candidate identity must bind every artifact to one immutable source revision.
- All required acceptance tests pass or a formally approved exception explicitly
  names the risk, compensating control, owner, and expiry.
- No critical/high security finding, open architecture blocker, unapproved ADR, or
  failed tenant/simulation test can be waived by release tooling alone.
- Evidence is immutable and access-controlled. Signed URLs, local paths, screenshots,
  and mutable branch links are not durable evidence.
- “Phase 0” generates no release artifact and does not authorize deployment.

### Post-M1 Render preview evidence

| Check | Result |
|---|---|
| Container build | Passed locally with locked production dependencies |
| Render bootstrap | Passed locally: managed-style `DATABASE_URL`, migrations, runtime role, seed and API start |
| Public identity boundary | Passed: demo identities are enabled only in `preview`; production remains OIDC-only |
| Public UI | Passed: same-origin credential load, simulation controls and health readiness |
| Security review | Passed: independent review found no high-confidence blockers for synthetic preview |

### Post-M1 M2 multi-target evidence

| Check | Result |
|---|---|
| Multi-target onboarding | Passed: all five synthetic targets persist independent ready/disabled state and monotonic auth revision |
| Credential protection | Passed: credential references remain internal and are excluded from target responses |
| Disambiguation | Passed: ambiguous query candidates require exact target ID; tenant-owned resource membership is validated |
| Governed binding | Passed: agents and dashboards require current ready targets with matching target ID |
| Approval invalidation | Passed: rotating target auth after proposal issuance fails closed before a simulated effect |
| Browser journey | Passed: ready target selected; exact `target_auth_revision` approved and independently verified; [screenshot](screenshots/m2-target-auth-verified.png) |
| Discovery limits | Passed: duplicate target keys and discovery above 100 targets are rejected |
| Fresh container smoke | Passed: zero-state PostgreSQL migration, runtime bootstrap, idempotent synthetic seed, readiness, demo session and M2 UI |
| Security review | Two medium findings fixed; follow-up review found no vulnerabilities |
| Locked suite | Passed locally: unit, frontend, 17 PostgreSQL integration, Ruff, strict mypy, Bandit and `pip-audit` |

### Post-M2 M3 bounded A2A evidence

| Check | Result |
|---|---|
| Card publication | Passed: immutable version/scope/hash card remains draft until deterministic evaluation |
| Evaluation | Passed: active definition, simulation/read-only mode and exact target auth bindings are required |
| Delegation | Passed: exact capability/target, bounded expiry and idempotency persist a deterministic synthetic result |
| Drift invalidation | Passed: target authentication rotation and definition changes invalidate delegation without execution |
| Suspension | Passed: approver suspension disables direct and delegated execution immediately |
| Durable suspension | Passed: operator rebuild cannot reactivate a suspended agent by name; integration test receives 403 |
| Security review | One medium suspension bypass fixed; follow-up review found no remaining vulnerabilities |
| Tenant isolation | Passed: another tenant cannot list or use the card or recover a delegation result |
| Locked suite | Passed locally: 54 Python tests (18 PostgreSQL tests), 2 Node tests, Ruff, strict mypy, Bandit and `pip-audit` |

### Post-M3 M4 quality and release-hardening evidence

| Check | Result |
|---|---|
| Deterministic corpus | Passed: 7/7 M4 A2A cases through production policy, zero failures, pinned SHA-256 `22a4b706…a18` |
| UI states | Passed in browser: ready, explicit-empty selection and denied approval; loading/error are live-region transitions |
| Accessibility contracts | Passed: five pages expose language/title/landmarks/labels; M1 forms, focus and reduced motion checked by Node |
| SBOM | Generator passed: CycloneDX 1.5 with 41 locked components, including both workspace packages |
| Release manifest | Generator passed: source revision, artifact byte counts and SHA-256 hashes plus manifest digest |
| Container scan | CI configured with fixable critical/high Trivy gate and JSON artifact; immutable run pending |
| Browser evidence | [M4 denied-state screenshot](screenshots/m4-ui-denied.png) |
| Review | Code review found six issues; all were fixed and follow-up found no significant issues |
| Locked suite | Passed locally: 56 Python tests (18 PostgreSQL), 5 Node tests, corpus runner, Ruff, strict mypy, Bandit and `pip-audit` |

### Post-M4 M5 operational resilience evidence

| Check | Result |
|---|---|
| Audit/outbox atomicity | Passed: forced rollback leaves neither audit nor outbox row |
| Retry/dead letter | Passed: injected failure increments attempts and reaches dead letter at configured max |
| Tenant isolation | Passed: other tenant cannot observe the demo outbox row |
| Request protection | Passed: payload above 64 KB returns 413; concurrency saturation returns 503 with `Retry-After` |
| Performance | Passed: 100 concurrent readiness calls at 16-request capacity remain below 1000 ms local p95 |
| Migration recovery | Passed: 0010 downgrade and upgrade round-trip |
| Backup/restore | Passed: custom dump restored to temporary PostgreSQL database and `audit_outbox` verified |
| Locked suite | Passed locally: 64 Python tests (20 PostgreSQL), 5 Node tests, Ruff, strict mypy, Bandit and `pip-audit` |
| Security review | Three medium findings fixed; follow-up found no significant issues including slow-upload capacity enforcement |

## Rollback and post-release fields (future)

Record migration compatibility, rollback-safe/forward-only decision, prior version,
rollback trigger, verification steps, incident channel, and post-release observation
window. All values are TBD.
