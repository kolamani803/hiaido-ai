# Operations runbook skeleton

Status: local simulation operations are executable. No production host, SLO, alert
route, or on-call ownership is established.

## Service inventory

| Component | Owner | Environment / endpoint | SLO / dependency | Runbook status |
|---|---|---|---|---|
| API | Copilot delivery | Local/Render preview | Request/readiness p95 budget | Local rehearsal |
| Outbox dispatcher | Embedded API | Local simulation | 50-row dispatch ceiling, max 3 attempts | Local rehearsal |
| PostgreSQL | Local Docker | PostgreSQL 16.9 | Backup/restore rehearsal | Local rehearsal |
| Provider adapters | TBD | None approved | TBD | TBD |
| Observability | TBD | Not selected | TBD | TBD |

## Pre-deployment checklist

- [ ] Approved architecture/scope and release revision
- [ ] Exact configuration, secret references, migration plan, and tenant RLS checks
- [ ] Dependency health and provider quota/terms confirmed
- [ ] Backup/restore and rollback path tested for the selected hosting platform
- [ ] Alert routes, dashboards, incident commander, and access reviewed
- [ ] Change window and customer communication requirements captured

## Health and alert taxonomy (target)

Monitor request rate, errors, duration; workflow queue depth/age; outbox lag; worker
retries/dead letters; provider error/limit/latency/usage; database connection and
transaction health; RLS/context failures; simulation/live mode counts; and audit
write failures. Do not place tenant payloads, prompt content, tokens, or database
connection strings in alerts.

Alert rules and thresholds are TBD until SLO/load baselines are approved.

Implemented local controls:

- 64 KB request payload ceiling.
- 16 concurrent API requests with a one-second queue acquisition budget.
- 50-row outbox dispatch ceiling and max three delivery attempts.
- Tenant-scoped outbox rows created in the audit transaction.
- `POST /api/v1/outbox/dispatch` simulates one bounded delivery batch.

## Incident playbooks

### Suspected tenant isolation breach

1. Stop affected tenant/provider paths or the service using the approved mechanism.
2. Preserve immutable access, audit, database, and deployment evidence.
3. Notify Security/Privacy and establish an incident record; do not query across
   tenants for convenience.
4. Disable affected identities/tokens/configuration and verify RLS/context.
5. Scope impact, contain and remediate under incident leadership.
6. Before recovery, pass AT-SEC-01–03 and obtain security approval.

Exact escalation contacts and commands are intentionally TBD.

### Provider outage or excess cost

Apply policy-level circuit break or disable an approved target, preserve queued work
without live retry storms, inspect rate/error/latency telemetry, and follow provider
contacts. Re-enable only after a bounded test and owner approval.

### Simulation safety concern

Disable simulation and implicated adapter, quarantine evidence, validate that no
live write/credential/notification occurred, and require AT-SEC-05 before recovery.

### Database migration/recovery

For the local lite profile, `make backup-rehearse` takes a custom PostgreSQL dump,
restores it into a temporary database, verifies the outbox relation, and removes
the temporary database. Run only against synthetic local data. Production backup,
retention, encryption, restore-region and approval procedures remain unselected.

## Recovery targets

RTO, RPO, backup retention, regional failover, and restore frequency are unestimated
and deferred with hosting ADR. Do not publish service promises before approval.

## Operational evidence

Every change/runbook exercise records who, when, revision, target, commands, result,
rollback, affected tenants/providers, and follow-up. Link evidence rather than
copying logs that could contain sensitive data.
