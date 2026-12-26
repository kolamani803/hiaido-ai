# M5 operational resilience backlog

**Baseline:** post-M4 resilience extension
**Authorization:** Product owner instruction to continue development

## Scope and exit rule

M5 adds durable simulated event delivery, bounded process capacity, and local
recovery proof without a live provider, remote worker, or production hosting promise.

| ID | Deliverable | Acceptance criteria | Status |
|---|---|---|---|
| M5-001 | Durable outbox | Every audit event atomically inserts one tenant-scoped outbox row; rollback removes both | Implemented |
| M5-002 | Bounded retries/dead letters | Dispatcher uses max attempts, delayed retry and dead-letter state | Implemented |
| M5-003 | Request limits | 64 KB payload ceiling, 16 in-flight requests and one-second acquisition budget return explicit responses | Implemented |
| M5-004 | Performance budget | 100 readiness requests at bounded concurrency remain below local 1000 ms p95 | Implemented |
| M5-005 | Backup/restore rehearsal | PostgreSQL custom backup restores to temporary database including `audit_outbox` | Implemented locally |
| M5-006 | Migration recovery | Outbox migration downgrade/upgrade runs without drift | Implemented |

## Explicitly outside M5

Distributed worker leases, remote message brokers, production autoscaling,
provider-specific backoff, regional failover, RTO/RPO promises, customer-data
backup, and live rollback automation.
