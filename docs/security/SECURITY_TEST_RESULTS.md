# Security results

Status: M1 local security and simulation tests execute successfully. Named
Architecture/Security release approval and a complete release scan bundle remain
pending. Bandit passed over `services/` and `packages/`, and `pip-audit` reports no
known vulnerabilities.

| Evidence ID | Activity | Required scope / gate | Status | Artifact / owner / date |
|---|---|---|---|---|
| SEC-E01 | Architecture threat-model review | TH-01–TH-13 dispositions | Pending | – |
| SEC-E02 | Tenant isolation test suite | AT-SEC-01–AT-SEC-03 | Passed local database/API scope; worker/cache/file scope remains deferred | 16 PostgreSQL integration tests, 2026-12-25 |
| SEC-E03 | Target injection/adversarial tests | TH-03, AT-SEC-04 | Passed server-selection and write-rejection scope | Unit/integration suite, 2026-12-25 |
| SEC-E04 | Simulation safety suite | TH-05, AT-SEC-05 | Passed in-process M1 scope; zero live adapter calls | Unit/integration suite, 2026-12-25 |
| SEC-E05 | SAST and dependency scan | Release candidate | Passed local Bandit and `pip-audit` | 2026-12-25; no findings |
| SEC-E06 | Secret and container scan | Images, code, CI logs | Not run | – |
| SEC-E07 | IaC policy scan | Hosting configuration | Deferred with hosting | – |
| SEC-E08 | Penetration test | Auth, tenancy, API, simulation, connectors | Not run | – |
| SEC-E09 | Privacy/retention review | Storage, exports, telemetry, provider data | Pending | – |
| SEC-E10 | Incident tabletop | Privileged abuse, tenant leak, provider outage | Planned | – |

## Result rules

Only link immutable artifacts generated from a reviewed source revision. Record tool
and version, scope, exceptions, severity summary, owner, and disposition. A “passed”
scan cannot override a failed acceptance criterion. Critical/high findings block
release until fixed or formally accepted under the threat-model exception process.
