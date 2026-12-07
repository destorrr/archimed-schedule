#!/usr/bin/env bash
# Run from the deployed project; BACKUP_DIR must point to an existing protected off-VM mount.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
: "${BACKUP_DIR:?Set BACKUP_DIR to a protected external backup directory}"
[[ -d "$BACKUP_DIR" ]] || { echo "Backup directory does not exist" >&2; exit 1; }
[[ "$BACKUP_DIR" = /* ]] || { echo "Use an absolute BACKUP_DIR" >&2; exit 1; }
exec 9>"$BACKUP_DIR/.archimed.lock"
flock -n 9 || exit 1
stamp=$(date -u +%Y%m%d)
target="$BACKUP_DIR/archimed-$stamp.dump"
tmp=$(mktemp "$BACKUP_DIR/.archimed-XXXXXX")
trap 'rm -f -- "$tmp"' EXIT
docker compose exec -T schedule-db sh -ec 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$tmp"
test -s "$tmp"
docker compose exec -T schedule-db pg_restore -l < "$tmp" > /dev/null
mv -f -- "$tmp" "$target"
# Keep the latest 30 successful daily files; never prune before successful dump.
mapfile -t copies < <(find "$BACKUP_DIR" -maxdepth 1 -type f -name 'archimed-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9].dump' -printf '%f\n' | sort -r)
for ((i=30;i<${#copies[@]};i++)); do rm -- "$BACKUP_DIR/${copies[i]}"; done
printf 'Backup OK: %s\n' "$target"
