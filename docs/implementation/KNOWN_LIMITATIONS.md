# Known limitations

This package contains a conditional local M1 simulation implementation. It does
**not** establish:

1. production-ready hosting, immutable release artifacts, or production CI evidence;
2. a selected runtime, package manager, hosting platform, region, or DR posture;
3. exact SLOs, capacity, throughput, latency, cost, or model quality claims;
4. OIDC issuer/claims configuration, an IdP integration, or production RBAC;
5. an approved provider/model, data processing terms, or prompt/response retention;
6. independent penetration resistance or every cache, queue, file and worker isolation boundary;
7. a complete release scan set, including SBOM, image/IaC scans, or secret scanning;
8. a completed quality corpus, evaluation thresholds, calibration, or safety testing;
9. deployment, backup/failover, incident, on-call, or operational rollback evidence;
10. an OpenAPI-generated executable contract, client, or compatibility guarantee;
11. audit-event immutability, evidence archival, or regulatory certification;
12. formal Gate 1 approval, production deployment, or post-M1 scope authorization.

The M1 estimates, PostgreSQL 16 working baseline, and 0.1.0 package label are planning
values. Uncertainty is captured in `DECISIONS_PENDING.md`; it is not silently resolved
by the examples. Any implementation claim must link to reproducible acceptance and
release artifacts.
