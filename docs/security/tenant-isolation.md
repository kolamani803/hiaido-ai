# Tenant-isolation design

Status: normative Phase 0 target; unimplemented and unverified.

## Invariants

1. Every tenant-owned row has a non-null `tenant_id`.
2. The only tenant value trusted by data access is derived from authenticated
   membership and set by the server.
3. Every tenant-owned table has RLS enabled and forced. Request and worker database
   roles cannot bypass it.
4. Tenant-scoped application errors hide resource existence (`404` rather than a
   distinguishable authorization response for unknown IDs).
5. Cross-tenant foreign keys, joins, full-text indexes, caches, events, exports,
   telemetry, and provider calls preserve isolation.
6. Simulation and live execution share these invariants; simulation is not an
   isolation exemption.

## Transaction context

The request context middleware authenticates issuer/audience/subject, verifies
membership, and selects an authorized tenant. It sets a transaction-local PostgreSQL
value such as:

```sql
SELECT set_config('app.current_tenant', $1, true);
```

The value is UUID-valued and compared against `tenant_id`. Connection pooling must
clear the value at transaction boundaries and prevent a prior request from leaving
context behind. `SET_CONFIG` from SQL is never exposed through raw application APIs.

## Policy shape

```sql
CREATE POLICY tenant_select ON tenant_owned_table
  FOR SELECT USING (
    tenant_id = current_setting('app.current_tenant', true)::uuid
  );
```

Insert/update policies additionally use `WITH CHECK`. Migrations require equivalent
automated checks for every new table. The administrative role used for migration and
backup is separate, least-privileged, audited, and unavailable to application pods.

## Verification matrix

| Test | Required result |
|---|---|
| A reads B's direct resource ID | 404; no event or resource details leaked |
| B's ID used in create/update FK | Rejected; no cross-tenant write |
| Pooled connection reused | No prior tenant context or data access |
| Worker with queued event | Tenant from validated durable work item only |
| Unset/malformed current tenant | Deny; never cast to a permissive fallback |
| RLS temporarily disabled or policy absent | Migration gate fails |
| Tenant included in search/cache/trace export | Keyed and visible only within tenant |
| Maintenance role credentials in app runtime | Secret/IAM test fails |

## Exceptions

The global provider catalog, schemas, and deployment metadata must be explicitly
classified as non-tenant data and inaccessible to ordinary tenant users unless
presented through a policy-filtered view. Cross-tenant support tooling requires a
documented break-glass workflow, time-bound authorization, and immutable audit.
None is approved in M1.
