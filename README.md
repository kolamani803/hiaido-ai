# Enterprise AI Operating System

Production-oriented, multi-tenant AI operations platform built from the
`docs/source/` specifications. The current repository contains a conditional M1 simulation implementation and a
Render-ready public preview, not a production release.

## Phase 0 status

- Target: architecture sign-off before M1 implementation.
- Current M1: two isolated tenants, connector discovery, graph, governed
  read-only agent, generated dashboard, investigation, and simulated approved
  remediation.
- Current M2: multi-target onboarding, exact target disambiguation, per-target
  authentication revisions, discovery fan-out limits, and fail-closed approvals.
- Current M4: deterministic quality corpus, explicit UI states, accessibility
  contracts, CycloneDX SBOM, release hashes, and CI image scanning.
- Live connectors and real credentials remain blocked.
- Public preview uses a dedicated synthetic tenant and short-lived demo identities.

## Commands

```sh
make test
make dev
make seed-demo
make prototype
```

The public preview deploys from `render.yaml`; a Render account must authorize the
blueprint before it provisions the web service and managed PostgreSQL database.

See `CLAUDE.md` and `docs/implementation/PHASE_STATUS.md` for the active
delivery rules and status.
