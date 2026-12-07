#!/usr/bin/env bash
# Non-destructive restore rehearsal in a new disposable database.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# = 1 && -f "$1" ]] || { echo "Usage: bash scripts/restore-check.sh /path/backup.dump" >&2; exit 2; }
dump=$(realpath "$1")
name="archimed_restore_$(date +%s)_$$"
docker compose exec -T schedule-db sh -ec 'createdb -U "$POSTGRES_USER" "$1"' sh "$name"
trap 'docker compose exec -T schedule-db sh -ec '\''dropdb -U "$POSTGRES_USER" "$1"'\'' sh "$name"' EXIT
docker compose exec -T schedule-db sh -ec 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$1"' sh "$name" < "$dump"
docker compose exec -T schedule-db sh -ec 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" -Atc "SELECT version_num FROM alembic_version"' sh "$name"
docker compose exec -T schedule-db sh -ec 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" -Atc "SELECT count(*) FROM displays"' sh "$name"
echo "Restore rehearsal OK"
