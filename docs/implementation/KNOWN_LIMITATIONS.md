# Known limitations

This package is a truthful Phase 0 design baseline. It does **not** establish:

1. runnable M1 product software, a database schema, migrations, or production CI;
2. a selected runtime, package manager, hosting platform, region, or DR posture;
3. exact SLOs, capacity, throughput, latency, cost, or model quality claims;
4. OIDC issuer/claims configuration, an IdP integration, or production RBAC;
5. an approved provider/model, data processing terms, or prompt/response retention;
6. verified RLS, cross-tenant isolation, penetration resistance, or end-to-end simulation safety;
7. a complete release scan set, including SBOM, image/IaC scans, or secret scanning;
8. a completed quality corpus, evaluation thresholds, calibration, or safety testing;
9. deployment, backup, recovery, incident, on-call, or rollback evidence;
10. an OpenAPI-generated executable contract, client, or compatibility guarantee;
11. audit-event immutability, evidence archival, or regulatory certification;
12. feature scope approval or authorization to begin M1 implementation.

The M1 estimates, PostgreSQL 16 working baseline, and 0.1.0 package label are planning
values. Uncertainty is captured in `DECISIONS_PENDING.md`; it is not silently resolved
by the examples. Any implementation claim must link to reproducible acceptance and
release artifacts.
