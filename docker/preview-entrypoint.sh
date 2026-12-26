#!/usr/bin/env sh
set -eu

: "${DATABASE_URL:?DATABASE_URL is required}"

MIGRATION_DATABASE_URL="$(
  printf '%s' "$DATABASE_URL" |
    sed 's|^postgresql://|postgresql+psycopg://|' |
    sed 's|^postgresql+asyncpg://|postgresql+psycopg://|'
)"
export MIGRATION_DATABASE_URL

uv run --frozen --no-dev alembic -c services/api/alembic.ini upgrade head
uv run --frozen --no-dev python -m enterprise_ai_ops.db.bootstrap

APP_DATABASE_URL="$(
  APP_DATABASE_ROLE="${APP_DATABASE_ROLE:?APP_DATABASE_ROLE is required}" \
  APP_DATABASE_PASSWORD="${APP_DATABASE_PASSWORD:?APP_DATABASE_PASSWORD is required}" \
  MIGRATION_DATABASE_URL="$MIGRATION_DATABASE_URL" \
  uv run --frozen --no-dev python -c '
import os
from urllib.parse import quote, urlsplit, urlunsplit

url = urlsplit(os.environ["MIGRATION_DATABASE_URL"])
host = url.hostname or ""
port = f":{url.port}" if url.port else ""
username = quote(os.environ["APP_DATABASE_ROLE"], safe="")
password = quote(os.environ["APP_DATABASE_PASSWORD"], safe="")
print(urlunsplit(("postgresql+asyncpg", f"{username}:{password}@{host}{port}", url.path, url.query, url.fragment)))
'
)"
export DATABASE_URL="$APP_DATABASE_URL"

uv run --frozen --no-dev python -m enterprise_ai_ops.simulation.seed
uv run --frozen --no-dev python -m enterprise_ai_ops.simulation.bootstrap_m1
exec uv run --frozen --no-dev uvicorn enterprise_ai_ops.api.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --proxy-headers
