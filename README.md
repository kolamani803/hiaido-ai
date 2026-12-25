# Enterprise AI Operating System

Production-oriented, multi-tenant AI operations platform built from the
`docs/source/` specifications. The current repository state is **Phase 0:
architecture and M1 preparation**, not a production release.

## Phase 0 status

- Target: architecture sign-off before M1 implementation.
- Current M1: two isolated tenants, connector discovery, graph, governed
  read-only agent, generated dashboard, investigation, and simulated approved
  remediation.
- Live connectors, public deployment, and real credentials are intentionally
  blocked pending human gates.

## Commands

```sh
make test
make dev
make seed-demo
make prototype
```

See `CLAUDE.md` and `docs/implementation/PHASE_STATUS.md` for the active
delivery rules and status.
