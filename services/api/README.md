# API service

The service runs as one modular-monolith FastAPI application. Development and test
authentication use an `JWT_SECRET_KEY` supplied through the environment. Production
requires `OIDC_ISSUER`, `OIDC_AUDIENCE`, and `OIDC_JWKS_URI`; local JWT verification
is intentionally unavailable there.

## Local database

Copy `.env.example` to `.env`; the example values are local-only placeholders.

```sh
make dev
make seed-db
```

`make migrate` runs Alembic with the migration-owner URL. `make seed-db` migrates,
then creates the simulation organization and test customer through the migration
connection. Runtime traffic uses the separate, non-bypass application login.

The PostgreSQL isolation suite is opt-in:

```sh
TEST_DATABASE_URL=postgresql+asyncpg://enterprise_ai_ops_app:local-runtime-only@localhost:5432/enterprise_ai_ops \
  make test-isolation
```

It must run against a database that has already received `make migrate` and
`make seed-db`. Do not treat RLS as verified unless this command passes.

Connector credential inputs must be allow-listed secret-manager references
(`vault://`, `kms://`, or `secret-manager://`). Raw credentials are rejected, and
ordinary connector responses exclude the stored reference value.

## Connector discovery

Connector configuration is protocol-neutral and contains only an adapter key,
transport, tenant environment, simulation flag, and optional credential
reference. It never accepts an endpoint or raw secret. M1 supplies a
simulation-only in-process adapter with a small synthetic MCP-compatible
contract; adapters must expose `discover()` and never perform live network work
in simulation mode.

Discovery stores an exact canonical source document, execution-target selector
metadata, and a fingerprinted capability manifest. A changed fingerprint
creates a new manifest version. Normalization preserves the original server
and tool while classifying operation and risk from generic protocol metadata.
Capabilities are pending and disabled by default; review can enable only
read-only capabilities. Writes remain disabled in M1.

Authenticated endpoints use the request's signed, tenant-scoped database
transaction:

- `POST /api/v1/connectors`
- `POST /api/v1/connectors/{id}/discoveries`
- `GET /api/v1/connectors/{id}/targets`
- `GET /api/v1/capabilities`
- `POST /api/v1/capabilities/{id}/review`
