# Deployment verification

No deployment has been attempted. No public URL or production endpoint exists.
The Phase 0 package only validates a local repository and a reproducible local
infrastructure profile.

## Local M1 recovery rehearsal

An integration test creates an exact approval bundle, disposes the FastAPI
application, starts a new application against the same PostgreSQL database,
reloads the approval, and completes the decision. The workflow reaches `verified`
and remains readable with its original independent before/after verification.
This validates API restart persistence only; it is not a database failover or
rollback rehearsal.

## Required future evidence

| Field | Status |
|---|---|
| Approved hosting account and region | Pending human gate |
| Immutable artifact digest | Not built |
| Helm/Terraform revision | Not implemented |
| Migration result | Not tested |
| Public endpoint probe | Not available |
| Rollback rehearsal | Not run |
