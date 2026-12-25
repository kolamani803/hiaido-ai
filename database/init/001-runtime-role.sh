#!/usr/bin/env bash
set -euo pipefail

: "${APP_DATABASE_ROLE:?APP_DATABASE_ROLE is required}"
: "${APP_DATABASE_PASSWORD:?APP_DATABASE_PASSWORD is required}"

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=login_role="$APP_DATABASE_ROLE" \
  --set=runtime_group="enterprise_ai_ops_runtime" \
  --set=login_password="$APP_DATABASE_PASSWORD" <<'SQL'
SELECT format(
  'CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',
  :'runtime_group'
) WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'runtime_group') \gexec

SELECT format(
  'CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %L',
  :'login_role',
  :'login_password'
) WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'login_role') \gexec

SELECT format(
  'ALTER ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',
  :'login_role'
) \gexec

SELECT format('GRANT %I TO %I', :'runtime_group', :'login_role') \gexec
SQL
