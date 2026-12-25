# Operations runbook skeleton

Status: non-operational placeholder. No service, environment, host, alert, or on-call
system exists.

## Service inventory

| Component | Owner | Environment / endpoint | SLO / dependency | Runbook status |
|---|---|---|---|---|
| API | TBD | Not deployed | TBD | TBD |
| Worker | TBD | Not deployed | TBD | TBD |
| PostgreSQL | TBD | Not selected | TBD | TBD |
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

No commands are provided because migration tooling and hosting are unselected. Run
only approved, rehearsed procedures with transaction and backup context.

## Recovery targets

RTO, RPO, backup retention, regional failover, and restore frequency are unestimated
and deferred with hosting ADR. Do not publish service promises before approval.

## Operational evidence

Every change/runbook exercise records who, when, revision, target, commands, result,
rollback, affected tenants/providers, and follow-up. Link evidence rather than
copying logs that could contain sensitive data.
