#!/usr/bin/env sh
set -eu

: "${POSTGRES_CONTAINER:=enterprise-ai-ops-postgres-1}"
: "${POSTGRES_DB:=enterprise_ai_ops}"
: "${POSTGRES_USER:=app}"

backup="$(mktemp)"
restore_log="$(mktemp)"
test_db="enterprise_ai_ops_restore_$(date +%s)_$$"
created=0
cleanup() {
  if [ "$created" -eq 1 ]; then
    docker exec "$POSTGRES_CONTAINER" dropdb -U "$POSTGRES_USER" --if-exists "$test_db" >/dev/null 2>&1 || true
  fi
  rm -f "$backup" "$restore_log"
}
trap cleanup EXIT INT TERM

docker exec "$POSTGRES_CONTAINER" \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom >"$backup"
docker exec "$POSTGRES_CONTAINER" \
  createdb -U "$POSTGRES_USER" -O "$POSTGRES_USER" "$test_db"
created=1
docker exec -i "$POSTGRES_CONTAINER" \
  pg_restore -U "$POSTGRES_USER" -d "$test_db" --clean --if-exists <"$backup" \
  >"$restore_log" 2>&1
docker exec "$POSTGRES_CONTAINER" \
  psql -U "$POSTGRES_USER" -d "$test_db" -v ON_ERROR_STOP=1 -Atc \
  "SELECT to_regclass('public.audit_outbox') IS NOT NULL;" |
  grep -qx t

printf '%s\n' "Backup/restore rehearsal passed for $POSTGRES_DB -> $test_db"
