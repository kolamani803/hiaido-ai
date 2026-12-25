# ADR-0002: PostgreSQL row-level security

- Status: Proposed (architecture sign-off pending)
- Date: 2026-12-25
- Supersedes: None

## Decision

PostgreSQL is the M1 system of record. Tenant-owned rows are protected with forced
RLS using a trusted transaction-local tenant context in addition to application
authorization. The application role must not own tables and must not bypass RLS.

## Rationale

Central transactions, constraints, auditable migrations, and RLS provide a practical
M1 isolation boundary while allowing a defense-in-depth control beneath service
logic. A separate identity provider remains authoritative for authentication.

## Consequences

- Every tenant table and index has an explicit isolation design and test.
- Connection pooling, superuser access, migrations, backups, analytics, and job
  processing are in the threat model.
- PostgreSQL-specific operations are an accepted portability cost.
- RLS is not a substitute for authorization: both must pass.

## Alternatives

Application-only filtering was rejected as a single point of omission. A database
per tenant and a separate data-control service were rejected for M1 cost and
operational complexity without a defined requirement.
